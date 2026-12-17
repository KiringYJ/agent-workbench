#Requires -Version 7.0
$ErrorActionPreference = 'Stop'

$runner = Join-Path (Split-Path -Parent $PSScriptRoot) 'skills/openai-api-credits/scripts/Invoke-OpenAIResponses.ps1'
$temporaryRoot = Join-Path ([IO.Path]::GetTempPath()) "openai-credits-test-$([guid]::NewGuid())"
$firstProject = Join-Path $temporaryRoot 'first-project'
$secondProject = Join-Path $temporaryRoot 'second project'
$caller = Join-Path $temporaryRoot 'caller'
$missingKeyProject = Join-Path $temporaryRoot 'missing-key'
$environmentNames = 'CODEX_API_KEY', 'OPENAI_API_KEY'
$savedEnvironment = @{}
$request = @{
    Prompt = 'Read-only fixture prompt.'
    Model = 'fixture-model'
    ReasoningEffort = 'medium'
    MaxOutputTokens = 42
}
$completedResponse = @{
    status = 'completed'
    output = @(
        @{ type = 'reasoning'; summary = @() }
        @{
            type = 'message'
            role = 'assistant'
            status = 'completed'
            content = @(@{ type = 'output_text'; text = 'API fixture output.' })
        }
    )
}
$fixture = @{
    HttpStatus = 200
    Response = $completedResponse
    ApiCalls = [System.Collections.Generic.List[hashtable]]::new()
    CodexCalls = [System.Collections.Generic.List[string[]]]::new()
    LoginStatus = 'Logged in using ChatGPT'
    LoginExitCode = 0
}

function Assert-True($Condition, $Message) {
    if (-not $Condition) {
        throw $Message
    }
}

function Assert-Failure([scriptblock]$Action, [string]$Pattern) {
    try {
        $null = & $Action
    } catch {
        Assert-True ($_.Exception.Message -match $Pattern) "Expected a terminating error matching '$Pattern'."
        return
    }
    throw "Expected a terminating error matching '$Pattern'."
}

function Assert-EnvironmentRestored {
    foreach ($name in $environmentNames) {
        Assert-True ([Environment]::GetEnvironmentVariable($name) -ceq "inherited-$name-fixture") "$name was not restored."
    }
}

function Invoke-RestMethod {
    param(
        $Method, $Uri, $Headers, $ContentType, $Body,
        [switch]$SkipHttpErrorCheck, $StatusCodeVariable, $TimeoutSec
    )

    $fixture.ApiCalls.Add(@{
        Method = [string]$Method
        Uri = [string]$Uri
        Authorization = [string]$Headers.Authorization
        ContentType = $ContentType
        Body = $Body | ConvertFrom-Json -AsHashtable
    })
    Assert-True ($SkipHttpErrorCheck -and $StatusCodeVariable) 'The API runner must inspect the structured HTTP error response.'
    Set-Variable -Name $StatusCodeVariable -Value $fixture.HttpStatus -Scope 1
    $fixture.Response
}

function codex {
    $fixture.CodexCalls.Add([string[]]$args)
    foreach ($name in $environmentNames) {
        Assert-True ([string]::IsNullOrEmpty([Environment]::GetEnvironmentVariable($name))) "Codex fallback inherited $name."
    }
    if ($args.Count -eq 2 -and $args[0] -eq 'login' -and $args[1] -eq 'status') {
        Set-Variable -Name LASTEXITCODE -Scope 1 -Value $fixture.LoginExitCode
        return $fixture.LoginStatus
    }
    Assert-True ($args[0] -eq 'exec') 'Unexpected Codex command.'
    Set-Variable -Name LASTEXITCODE -Scope 1 -Value 0
    'Codex fixture output.'
}

function Assert-Fallback([string]$ProjectRoot, [int]$ExpectedApiCalls) {
    $fixture.ApiCalls.Clear()
    $fixture.CodexCalls.Clear()
    $output = @(& $runner @request -ProjectRoot $ProjectRoot)
    Assert-True ($output.Count -eq 1 -and $output[0] -ceq 'Codex fixture output.') 'Expected only the Codex exec result.'
    Assert-True ($fixture.ApiCalls.Count -eq $ExpectedApiCalls) 'Unexpected API call count for fallback.'
    Assert-True ($fixture.CodexCalls.Count -eq 2) 'Expected Codex login status followed by exec.'
    $execArguments = $fixture.CodexCalls[1]
    $modelIndex = [array]::IndexOf($execArguments, '-m')
    Assert-True ($modelIndex -ge 0 -and $execArguments[$modelIndex + 1] -ceq $request.Model) 'Fallback changed the selected model.'
    $effortArguments = @($execArguments -cmatch '^model_reasoning_effort=')
    if ($request.ReasoningEffort) {
        Assert-True ($effortArguments.Count -eq 1 -and $effortArguments[0] -ceq "model_reasoning_effort=$($request.ReasoningEffort)") 'Fallback changed the selected effort.'
    } else {
        Assert-True ($effortArguments.Count -eq 0) 'Fallback forced an effort when none was selected.'
    }
    $rootIndex = [array]::IndexOf($execArguments, '-C')
    $sandboxIndex = [array]::IndexOf($execArguments, '--sandbox')
    Assert-True ($rootIndex -ge 0 -and $execArguments[$rootIndex + 1] -ceq $ProjectRoot) 'Codex exec used the wrong project root.'
    Assert-True ($sandboxIndex -ge 0 -and $execArguments[$sandboxIndex + 1] -ceq 'read-only') 'Codex exec did not use a read-only sandbox.'
    Assert-True ($execArguments -ccontains 'model_provider="openai"' -and $execArguments -ccontains 'forced_login_method="chatgpt"') 'Codex exec did not require the ChatGPT sign-in.'
    Assert-EnvironmentRestored
}

try {
    foreach ($name in $environmentNames) {
        $savedEnvironment[$name] = [Environment]::GetEnvironmentVariable($name)
        [Environment]::SetEnvironmentVariable($name, "inherited-$name-fixture")
    }
    $null = New-Item -ItemType Directory -Path $firstProject, $secondProject, $caller, $missingKeyProject -Force
    Set-Content -LiteralPath (Join-Path $firstProject '.env') -Value 'CODEX_API_KEY=first-project-fixture'
    Set-Content -LiteralPath (Join-Path $secondProject '.env') -Value 'CODEX_API_KEY="second-project-fixture"'
    Set-Content -LiteralPath (Join-Path $caller '.env') -Value 'CODEX_API_KEY=caller-directory-fixture'

    Push-Location -LiteralPath $caller
    try {
        $output = @(& $runner @request -ProjectRoot $firstProject)
        Assert-True ($output.Count -eq 1 -and $output[0] -ceq 'API fixture output.') 'Failed to extract the assistant output text.'
        $null = & $runner @request -ProjectRoot $secondProject
        $null = & $runner @request
        Assert-True ($fixture.ApiCalls.Count -eq 3) 'Expected one API call per run.'
        Assert-True ($fixture.ApiCalls[0].Authorization -ceq 'Bearer first-project-fixture') 'First project did not use its own key.'
        Assert-True ($fixture.ApiCalls[1].Authorization -ceq 'Bearer second-project-fixture') 'Quoted key for the second project did not stay project-local.'
        Assert-True ($fixture.ApiCalls[2].Authorization -ceq 'Bearer caller-directory-fixture') 'The omitted project root did not default to the current directory.'
        $apiCall = $fixture.ApiCalls[0]
        Assert-True ($apiCall.Method -eq 'Post' -and $apiCall.Uri -ceq 'https://api.openai.com/v1/responses') 'Unexpected Responses API endpoint or method.'
        Assert-True ($apiCall.ContentType -eq 'application/json') 'Expected a JSON request.'
        Assert-True ($apiCall.Body.input -ceq $request.Prompt -and $apiCall.Body.model -ceq $request.Model) 'The API request changed the prompt or model.'
        Assert-True ($apiCall.Body.reasoning.effort -ceq $request.ReasoningEffort -and $apiCall.Body.max_output_tokens -eq $request.MaxOutputTokens) 'The API request omitted selected options.'
        Assert-True ($apiCall.Body.store -eq $false) 'Expected the request to disable response storage.'
        Assert-True ($fixture.CodexCalls.Count -eq 0) 'Successful API calls unexpectedly used Codex.'

        $selectedEffort = $request.ReasoningEffort
        $request.Remove('ReasoningEffort')
        $null = & $runner @request -ProjectRoot $firstProject
        Assert-True (-not $fixture.ApiCalls[-1].Body.Contains('reasoning')) 'API request forced an effort when none was selected.'
        Assert-Fallback $missingKeyProject 0
        $request.ReasoningEffort = $selectedEffort

        $fixture.HttpStatus = 429
        $fixture.Response = @{ error = @{ code = 'credit_balance_exhausted' } }
        Assert-Fallback $secondProject 1
        Assert-Fallback $missingKeyProject 0

        $fixture.ApiCalls.Clear()
        $fixture.CodexCalls.Clear()
        foreach ($errorCode in 'rate_limit_exceeded', 'project_budget_exceeded') {
            $fixture.Response = @{ error = @{ code = $errorCode } }
            Assert-Failure { & $runner @request -ProjectRoot $firstProject } "HTTP 429.*$errorCode"
        }
        $fixture.HttpStatus = 403
        $fixture.Response = @{ error = @{ code = 'credit_balance_exhausted' } }
        Assert-Failure { & $runner @request -ProjectRoot $firstProject } 'HTTP 403.*credit_balance_exhausted'
        $fixture.HttpStatus = 200
        $fixture.Response = @{
            status = 'incomplete'
            incomplete_details = @{ reason = 'max_output_tokens' }
            output = $completedResponse.output
        }
        Assert-Failure { & $runner @request -ProjectRoot $firstProject } 'incomplete|max_output_tokens'
        Assert-True ($fixture.ApiCalls.Count -eq 4 -and $fixture.CodexCalls.Count -eq 0) 'An ineligible API response invoked Codex.'

        $fixture.ApiCalls.Clear()
        $fixture.CodexCalls.Clear()
        $fixture.LoginStatus = 'Logged in using an API key'
        Assert-Failure { & $runner @request -ProjectRoot $missingKeyProject } 'login|sign.?in|ChatGPT'
        $fixture.LoginStatus = 'Not Logged in using ChatGPT'
        Assert-Failure { & $runner @request -ProjectRoot $missingKeyProject } 'login|sign.?in|ChatGPT'
        $fixture.LoginStatus = 'Not logged in'
        $fixture.LoginExitCode = 1
        Assert-Failure { & $runner @request -ProjectRoot $missingKeyProject } 'login|sign.?in|ChatGPT'
        Assert-True ($fixture.ApiCalls.Count -eq 0 -and $fixture.CodexCalls.Count -eq 3) 'Invalid status triggered an API request or Codex exec.'
        Assert-EnvironmentRestored
    } finally {
        Pop-Location
    }
} finally {
    foreach ($name in $savedEnvironment.Keys) {
        [Environment]::SetEnvironmentVariable($name, $savedEnvironment[$name])
    }
    if (Test-Path -LiteralPath $temporaryRoot) {
        $resolvedTemporaryRoot = (Resolve-Path -LiteralPath $temporaryRoot).ProviderPath
        if ($resolvedTemporaryRoot -ceq $temporaryRoot) {
            Remove-Item -LiteralPath $resolvedTemporaryRoot -Recurse -Force
        }
    }
}

'OpenAI API credits tests passed.'

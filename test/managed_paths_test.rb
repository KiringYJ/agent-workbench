# frozen_string_literal: true

require "fileutils"
require "json"
require "minitest/autorun"
require "tmpdir"
require "yaml"
require_relative "../skills/sync-agent-workbench/scripts/managed_paths"
require_relative "../skills/sync-agent-workbench/scripts/migrate_lockfile"
require_relative "../skills/sync-agent-workbench/scripts/verify_skill_mirror"

class ManagedPathsTest < Minitest::Test
  FIXTURES = Pathname(__dir__) / "fixtures"
  WORKBENCH = FIXTURES / "workbench"
  PROMPT = "create-agent-skill"
  SKILL = "sync-agent-workbench"
  PATHS = AgentWorkbench::ManagedPaths
  MIGRATION = AgentWorkbench::LockfileMigration
  MIGRATION_ERROR = AgentWorkbench::LockfileMigrationError

  def test_manifest_resolves_compact_names_in_order_and_keeps_explicit_legacy_paths
    compact = {
      "modules" => %w[base tools/codex],
      "profiles" => %w[research base],
      "portable_prompts" => [PROMPT],
      "portable_skills" => [SKILL],
      "templates" => { "claude_tier_agents" => { "path" => "templates/claude-agents" } }
    }
    assert_equal [["base", "guide/base.md"], ["tools/codex", "guide/tools/codex.md"]],
                 PATHS.manifest_paths(compact, "modules").to_a
    assert_equal [["research", "profiles/research.yaml"], ["base", "profiles/base.yaml"]],
                 PATHS.manifest_paths(compact, "profiles").to_a
    assert_equal({ "claude_tier_agents" => "templates/claude-agents" }, PATHS.manifest_paths(compact, "templates"))

    legacy = YAML.safe_load_file(WORKBENCH / "manifest.yaml")
    %w[portable_prompts portable_skills].each do |section|
      assert_equal PATHS.manifest_paths(legacy, section), PATHS.manifest_paths(compact, section)
    end
    legacy["portable_prompts"][PROMPT]["path"] = ".\\alternative\\prompt.md"
    assert_equal({ PROMPT => "alternative/prompt.md" }, PATHS.manifest_paths(legacy, "portable_prompts"))
  end

  def test_manifest_rejects_duplicate_names_and_invalid_section_forms
    {
      "portable_skills" => [[SKILL, SKILL], [nil], [1], ["../skill"], ["skills/nested"], ["skill\\nested"]],
      "modules" => [["tools/../codex"], ["tools//codex"], ["tools/codex/"]],
      "templates" => [["claude-tier-agents"]],
      "legacy_prompts" => [[PROMPT, PROMPT], { PROMPT => { "path" => "prompts/#{PROMPT}.md" } }]
    }.each do |section, invalid_values|
      invalid_values.each do |entries|
        assert_raises(PATHS::Error, "accepted #{section}: #{entries.inspect}") do
          PATHS.manifest_paths({ section => entries }, section)
        end
      end
    end
  end

  def test_legacy_explicit_paths_reject_traversal_absolute_paths_and_invalid_types
    [nil, 1, ".", "/outside.md", "\\\\host\\share\\outside.md", "C:outside.md", "C:/outside.md",
     "inside/../outside.md", "inside\\..\\outside.md", "inside/.. /outside.md", "inside/name\0.md"].each do |path|
      manifest = { "portable_prompts" => { PROMPT => { "path" => path } } }
      assert_raises(PATHS::Error, "accepted #{path.inspect}") { PATHS.manifest_paths(manifest, "portable_prompts") }
    end
  end

  def test_skill_file_enumeration_rejects_symlinks_in_sources_and_reports_them_in_mirrors
    Dir.mktmpdir("agent-workbench-paths") do |directory|
      root = Pathname(directory)
      skill = root / "skill"
      FileUtils.mkdir_p(skill)
      (skill / ".managed").write("managed dotfile\n")
      target = root / "local"
      target.write("outside skill\n")
      link = skill / "local"

      assert_equal [".managed"], PATHS.relative_entries(skill, source_boundary: root)
      begin
        File.symlink(target, link)
      rescue Errno::EACCES, Errno::EPERM, NotImplementedError
        skip "symbolic links are unavailable in this environment"
      end

      assert_equal %w[.managed local], PATHS.relative_entries(skill)
      error = assert_raises(PATHS::Error) { PATHS.relative_entries(skill, source_boundary: root) }
      assert_includes error.message, "registered source contains a symlink"
    end
  end

  def test_both_commands_accept_compact_registrations
    Dir.mktmpdir("agent-workbench-paths") do |directory|
      workbench = Pathname(directory) / "workbench"
      consumer = Pathname(directory) / "consumer"
      FileUtils.cp_r(WORKBENCH, workbench)
      manifest = { "portable_prompts" => [PROMPT], "portable_skills" => [SKILL], "legacy_prompts" => [SKILL] }
      (workbench / "manifest.yaml").write(YAML.dump(manifest))
      FileUtils.mkdir_p(consumer / ".agents")
      FileUtils.cp_r(workbench / "prompts", consumer / ".agents")
      FileUtils.cp_r(workbench / "skills", consumer / ".agents")
      FileUtils.mkdir_p(consumer / ".claude")
      FileUtils.cp_r(workbench / "skills", consumer / ".claude")

      assert_empty AgentWorkbench::SkillMirror.verify(workbench, consumer, claude: true)
      migrated = migrate(fixture_ledger, manifest, consumer, workbench: workbench)
      assert_equal 2, migrated.fetch("schemaVersion")
      assert_equal "3" * 40, migrated.dig("scopes", "portable_prompts", "resolvedCommit")
    end
  end

  def test_legacy_prompt_migration_preserves_evidence_without_touching_local_files_or_scope
    Dir.mktmpdir("agent-workbench-paths") do |directory|
      consumer = Pathname(directory) / "consumer"
      workbench = Pathname(directory) / "workbench"
      local_file = consumer / ".agents/prompts/#{PROMPT}.md"
      FileUtils.mkdir_p(local_file.parent)
      local_file.write("local edits\n")

      input, original = legacy_prompt_ledger
      migrated = migrate(input, { "legacy_prompts" => [PROMPT] }, consumer, workbench: workbench)
      migrated_prompt = migrated.fetch("installedArtifacts").fetch(0)

      expected = original.except("capability", "vendor").merge("id" => "portable_prompt:#{PROMPT}")
      assert_equal expected, migrated_prompt
      assert_equal input.dig("scopes", "portable_prompts"), migrated.dig("scopes", "portable_prompts")
      assert_equal "local edits\n", local_file.read
      refute_path_exists workbench

      local_file.delete
      assert_equal migrated, migrate(input, { "legacy_prompts" => [PROMPT] }, consumer, workbench: workbench)
      refute_path_exists local_file

      # v1 allowed the registered output and source to identify an unnamed prompt.
      original.delete("name")
      assert_equal migrated, migrate(input, { "legacy_prompts" => [PROMPT] }, consumer, workbench: workbench)
    end
  end

  def test_legacy_prompt_migration_rejects_unknown_overlapping_and_mismatched_records
    input, = legacy_prompt_ledger
    consumer = WORKBENCH / "unused-consumer"

    error = assert_raises(MIGRATION_ERROR) { migrate(input, { "legacy_prompts" => ["another-prompt"] }, consumer) }
    assert_includes error.message, "no registered destination"

    overlapping = { "portable_prompts" => [PROMPT], "legacy_prompts" => [PROMPT] }
    error = assert_raises(MIGRATION_ERROR) { migrate(input, overlapping, consumer) }
    assert_includes error.message, "both active and legacy"

    {
      "name" => "another-prompt",
      "scope" => "portable_skills",
      "kind" => "portable_skill",
      "sourcePath" => "prompts/another-prompt.md",
      "outputPath" => ".agents/prompts/another-prompt.md"
    }.each do |key, value|
      input, prompt = legacy_prompt_ledger
      prompt[key] = value
      assert_raises(MIGRATION_ERROR, "accepted mismatched #{key}") do
        migrate(input, { "legacy_prompts" => [PROMPT] }, consumer)
      end
    end
  end

  def test_migration_rejects_duplicate_ids_created_by_legacy_id_normalization
    input, = legacy_prompt_ledger
    entrypoint = fixture_ledger.fetch("installedArtifacts").first
    entrypoint["id"] = "portable_prompt:#{PROMPT}"
    input.fetch("installedArtifacts") << entrypoint

    error = assert_raises(MIGRATION_ERROR) do
      migrate(input, { "legacy_prompts" => [PROMPT] }, WORKBENCH / "unused-consumer")
    end
    assert_includes error.message, "same v2 artifact id"
  end

  private

  def fixture_ledger
    JSON.parse((FIXTURES / "lockfile-v1.json").read)
  end

  def legacy_prompt_ledger
    input = fixture_ledger
    prompt = input.fetch("installedArtifacts").find { |artifact| artifact["name"] == PROMPT }
    prompt["id"] = "legacy:#{PROMPT}"
    prompt["localEditEvidence"] = { "changed" => true }
    input["installedArtifacts"] = [prompt]
    [input, prompt]
  end

  def migrate(input, manifest, consumer, workbench: WORKBENCH)
    MIGRATION.migrate(
      input, manifest, workbench_root: workbench, consumer_root: consumer,
      expected_repo: "KiringYJ/agent-workbench", expected_branch: "main", expected_requested_ref: "main",
      manifest_digest: "sha256:#{'2' * 64}", resolved_commit: "3" * 40, reconciled_at: "2026-08-13T12:00:00Z"
    )
  end
end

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

  def test_packs_expand_in_registration_order_without_implicit_optional_skills
    manifest = { "portable_skills" => %w[common a b c],
                 "skill_packs" => { "core" => ["common"], "one" => %w[b a], "two" => %w[c b] } }
    assert_equal ["common"], PATHS.selected_skills(manifest, {}).keys
    assert_equal %w[common a b], PATHS.selected_skills(manifest, "skill_packs" => ["one"]).keys
    assert_equal %w[common a b c], PATHS.selected_skills(manifest, "skill_packs" => %w[two one]).keys
    assert_empty PATHS.selected_skills(manifest, "targets" => { "portable_skills" => false })
    [nil, "one", ["missing"], ["../one"], [nil], %w[one one]].each do |bad|
      assert_raises(PATHS::Error) { PATHS.selected_skills(manifest, "skill_packs" => bad) }
    end
    [{}, [], { "core" => [] }, { "core" => "common" }, { "core" => ["bad"] },
     { "core" => %w[common common] }, { "core" => ["common"], "../bad" => ["a"] }].each do |bad|
      assert_raises(PATHS::Error) { PATHS.selected_skills(manifest.merge("skill_packs" => bad), {}) }
    end
    legacy = manifest.except("skill_packs")
    assert_equal %w[common a b c], PATHS.selected_skills(legacy, {}).keys
    assert_raises(PATHS::Error) { PATHS.selected_skills(legacy, "skill_packs" => ["one"]) }
  end

  def test_optional_resources_follow_consumer_selection_across_both_mirrors
    Dir.mktmpdir("agent-workbench-packs") do |directory|
      workbench = Pathname(directory) / "workbench"
      consumer = Pathname(directory) / "consumer"
      FileUtils.cp_r(WORKBENCH, workbench)
      manifest = { "portable_skills" => [SKILL, "extra"], "skill_packs" => { "core" => [SKILL], "math" => ["extra"] } }
      (workbench / "manifest.yaml").write(YAML.dump(manifest))
      %w[.agents .claude].each do |surface|
        FileUtils.mkdir_p(consumer / surface)
        FileUtils.cp_r(workbench / "skills", consumer / surface)
      end
      extra = workbench / "skills/extra"
      FileUtils.mkdir_p(extra / "LICENSES")
      %w[SKILL.md LICENSE NOTICE.md LICENSES/MIT.txt].each { |path| (extra / path).write(path) }
      verify = -> { AgentWorkbench::SkillMirror.verify(workbench, consumer, claude: true) }
      assert_empty verify.call
      config = consumer / ".agent-workbench.yaml"
      config.write("skill_packs: [math]\n")
      assert_equal 8, verify.call.length
      %w[.agents .claude].each { |surface| FileUtils.cp_r(extra, consumer / surface / "skills") }
      assert_empty verify.call
      (consumer / ".agents/skills/extra/LICENSE").delete
      (consumer / ".claude/skills/extra/LICENSES/MIT.txt").write("changed")
      assert_equal [".agents/skills/extra/LICENSE: missing managed file",
                    ".claude/skills/extra/LICENSES/MIT.txt: content differs from registered source"], verify.call
      config.write("skill_packs: []\n")
      assert_empty verify.call
      assert_path_exists consumer / ".claude/skills/extra/NOTICE.md"
      config.write("skill_packs: [unknown]\n")
      assert_raises(AgentWorkbench::SkillMirrorVerificationError) { verify.call }
    end
  end

  def test_pack_preview_respects_inherited_target_and_project_override
    Dir.mktmpdir("agent-workbench-profile") do |directory|
      root = Pathname(directory)
      (root / "manifest.yaml").write("profiles: [base, research]\nportable_skills: [one, two]\nskill_packs: {core: [one], lean: [two]}\n")
      (root / "profiles").mkdir
      (root / "profiles/research.yaml").write("extends: base\n")
      base = root / "profiles/base.yaml"
      base.write("targets: {portable_skills: false}\n")
      config = root / ".agent-workbench.yaml"
      config.write("profile: research\nskill_packs: [lean]\n")
      assert_empty AgentWorkbench::SkillMirror.selection(root, root)
      config.open("a") { |file| file.puts "targets: {portable_skills: true}" }
      assert_equal %w[one two], AgentWorkbench::SkillMirror.selection(root, root).keys
      base.write("extends: research\n")
      assert_raises(AgentWorkbench::SkillMirrorVerificationError) { AgentWorkbench::SkillMirror.selection(root, root) }
    end
  end

  def test_both_commands_reject_non_boolean_targets_even_when_overridden
    Dir.mktmpdir("agent-workbench-profile") do |directory|
      root = Pathname(directory)
      manifest = YAML.safe_load_file(WORKBENCH / "manifest.yaml").merge("profiles" => %w[base child])
      (root / "manifest.yaml").write(YAML.dump(manifest))
      (root / "profiles").mkdir
      [[nil, true, false], [true, "invalid", false], [true, false, 1]].each do |base, child, project|
        (root / "profiles/base.yaml").write(YAML.dump("targets" => { "claude" => base }))
        (root / "profiles/child.yaml").write(YAML.dump("extends" => "base", "targets" => { "claude" => child }))
        (root / ".agent-workbench.yaml").write(YAML.dump("profile" => "child", "targets" => { "claude" => project }))
        assert_invalid_workflow_inputs(root, manifest)
      end
    end
  end

  def test_both_commands_reject_nonstandard_legacy_skill_entrypoints
    Dir.mktmpdir("agent-workbench-entry") do |directory|
      root = Pathname(directory)
      manifest = YAML.safe_load_file(WORKBENCH / "manifest.yaml")
      registration = manifest.fetch("portable_skills").fetch(SKILL)
      registration["path"] = ".\\alternative\\SKILL.md"
      assert_equal "alternative/SKILL.md", PATHS.selected_skills(manifest, {}).fetch(SKILL)
      %w[README.md skill.md NOTSKILL.md].each do |entry|
        registration["path"] = "alternative/#{entry}"
        (root / "manifest.yaml").write(YAML.dump(manifest))
        assert_invalid_workflow_inputs(root, manifest)
      end
    end
  end

  def test_v1_migration_preserves_deselected_evidence_without_verifying_stale_outputs
    Dir.mktmpdir("agent-workbench-disabled") do |directory|
      consumer = Pathname(directory)
      FileUtils.mkdir_p(consumer / ".agents")
      FileUtils.cp_r(WORKBENCH / "skills", consumer / ".agents")
      FileUtils.cp_r(WORKBENCH / "prompts", consumer / ".agents")
      manifest = YAML.safe_load_file(WORKBENCH / "manifest.yaml")
      ledger = fixture_ledger
      old = ledger.fetch("installedArtifacts").last
      config = consumer / ".agent-workbench.yaml"
      config.write("targets: {claude: false}\n")
      migrated = migrate(ledger, manifest, consumer)
      mirror = migrated.fetch("installedArtifacts").last
      assert_equal "portable_skill:#{SKILL}:claude", mirror.fetch("id")
      %w[sourceChecksum lastAppliedOutputChecksum resourceManifest localEditEvidence].each do |field|
        assert_equal old.fetch(field), mirror.fetch(field)
      end
      refute_path_exists consumer / ".claude"
      config.write("targets: {portable_skills: false}\n")
      migrated = migrate(ledger, manifest, consumer)
      assert_equal ledger.dig("scopes", "portable_skills"), migrated.dig("scopes", "portable_skills")
      assert_equal ledger["installedArtifacts"][-2]["sourceChecksum"], migrated["installedArtifacts"][-2]["sourceChecksum"]
      config.write("targets: {claude: true}\n")
      assert_raises(MIGRATION_ERROR) { migrate(ledger, manifest, consumer) }
    end
  end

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

  def assert_invalid_workflow_inputs(root, manifest)
    assert_raises(AgentWorkbench::SkillMirrorVerificationError) { AgentWorkbench::SkillMirror.selection(root, root) }
    error = assert_raises(MIGRATION_ERROR) { migrate(fixture_ledger, manifest, root, workbench: root) }
    assert_instance_of PATHS::Error, error.cause
  end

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

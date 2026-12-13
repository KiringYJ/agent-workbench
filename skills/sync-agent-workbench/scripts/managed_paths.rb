# frozen_string_literal: true

require "pathname"

module AgentWorkbench
  module ManagedPaths
    class Error < StandardError; end

    PATH_PATTERNS = {
      "modules" => "guide/%s.md",
      "profiles" => "profiles/%s.yaml",
      "portable_prompts" => "prompts/%s.md",
      "portable_skills" => "skills/%s/SKILL.md",
      "legacy_prompts" => "prompts/%s.md"
    }.freeze
    COMPACT_NAME = /\A[a-z0-9]+(?:-[a-z0-9]+)*\z/
    LEGACY_NAME = /\A[a-zA-Z0-9_][a-zA-Z0-9_.-]*\z/

    module_function

    def manifest_paths(manifest, section, required: true)
      unless manifest.is_a?(Hash)
        raise Error, "manifest must be a mapping"
      end
      return {} if !required && !manifest.key?(section)

      entries = manifest.fetch(section)
      if entries.is_a?(Array) && PATH_PATTERNS.key?(section)
        return entries.each_with_object({}) do |name, paths|
          validate_name!(name, section, COMPACT_NAME)
          raise Error, "duplicate manifest #{section} name: #{name}" if paths.key?(name)

          paths[name] = normalize_path(format(PATH_PATTERNS.fetch(section), name))
        end
      end

      if entries.is_a?(Hash) && section != "legacy_prompts"
        return entries.to_h do |name, entry|
          validate_name!(name, section, LEGACY_NAME)
          unless entry.is_a?(Hash) && entry.key?("path")
            raise Error, "manifest #{section}.#{name} must define a path"
          end

          [name, normalize_path(entry.fetch("path"))]
        end
      end

      expected = case section
                 when "legacy_prompts" then "a sequence of names"
                 when "templates" then "a mapping"
                 else "a sequence of names or a mapping"
                 end
      raise Error, "manifest #{section} must be #{expected}"
    end

    def validate_name!(name, section, pattern)
      if name.is_a?(String)
        components = section == "modules" ? name.split("/", -1) : [name]
        return if components.any? && components.all? { |part| part.match?(pattern) && safe_component?(part) }
      end

      raise Error, "invalid manifest #{section} name: #{name.inspect}"
    end

    def normalize_path(path)
      if path.is_a?(String)
        value = path.tr("\\", "/")
        components = value.split("/").reject { |part| part.empty? || part == "." }
        if !value.start_with?("/") && components.any? && components.all? { |part| safe_component?(part) }
          return components.join("/")
        end
      end

      raise Error, "unsafe repository-relative path: #{path.inspect}"
    end

    def safe_component?(component)
      component != ".." && !component.match?(/[\x00-\x1f:*?"<>|]/) && !component.end_with?(".", " ") &&
        !component.match?(/\A(?:CON|PRN|AUX|NUL|COM[1-9¹²³]|LPT[1-9¹²³])(?:\.|\z)/i)
    end

    def safe_join(root, relative_path)
      root / normalize_path(relative_path)
    end

    def relative_entries(directory, source_boundary: nil)
      if source_boundary
        unless directory.directory?
          raise Error, "missing registered source directory: #{directory}"
        end
        if symlink_component?(directory, source_boundary)
          raise Error, "registered source uses a symlink: #{directory}"
        end
      end

      directory.glob("**/*", File::FNM_DOTMATCH).filter_map do |path|
        if path.symlink?
          raise Error, "registered source contains a symlink: #{path}" if source_boundary
        elsif !path.file?
          next
        end

        relative_path = path.relative_path_from(directory).to_s
        if source_boundary && normalize_path(relative_path) != relative_path
          raise Error, "registered source has a non-portable relative path: #{relative_path.inspect}"
        end

        relative_path
      end.sort
    end

    def symlink_component?(path, boundary)
      current = path
      loop do
        return true if current.symlink?
        return false if current == boundary || current == current.parent

        current = current.parent
      end
    end
  end
end

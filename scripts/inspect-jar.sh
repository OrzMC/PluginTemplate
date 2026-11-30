#!/usr/bin/env bash
set -euo pipefail

jar_file="${1:-}"
if [[ -z "$jar_file" ]]; then
  jar_file="$(find plugin-paper/build/libs -maxdepth 1 -name 'OrzMCPluginTemplate-*.jar' ! -name '*-folia-acceptance.jar' ! -name '*-sources.jar' -print -quit)"
fi
if [[ ! -f "$jar_file" ]]; then
  echo "Plugin JAR not found: $jar_file" >&2
  exit 1
fi

jar_bin="${JAVA_HOME:+${JAVA_HOME%/}/bin/jar}"
if [[ ! -x "$jar_bin" ]]; then
  jar_bin="$(command -v jar || true)"
fi
if [[ -z "$jar_bin" ]]; then
  echo "jar not found: set JAVA_HOME to a JDK 25 install or put jar on PATH" >&2
  exit 127
fi

contents="$("$jar_bin" tf "$jar_file")"
for required in \
  "plugin.yml" \
  "cn/orzmc/template/paper/TemplatePlugin.class" \
  "cn/orzmc/template/core/lifecycle/ModuleManager.class"; do
  if ! grep -Fqx "$required" <<<"$contents"; then
    echo "Required entry missing from JAR: $required" >&2
    exit 1
  fi
done

for forbidden_prefix in "org/bukkit/" "io/papermc/paper/"; do
  if grep -Fq "$forbidden_prefix" <<<"$contents"; then
    echo "Server-provided API was bundled into the plugin JAR: $forbidden_prefix" >&2
    exit 1
  fi
done

echo "JAR structure is valid: $jar_file"

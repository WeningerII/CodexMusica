#!/usr/bin/env bash
set -euo pipefail

# The image build also holds the canonical catalog, retained assets and
# export staging files. Preserve room for those on smaller hosted runners.
# Run 47386047325 already had 85 GiB free before deleting either SDK.
free_bytes=$(df -B1 --output=avail / /var/lib/docker |
  awk 'NR > 1 && (free == "" || $1 < free) { free = $1 } END { print free }')
echo "Disk bytes before SDK cleanup"
df -B1 / /var/lib/docker
if [[ ! $free_bytes =~ ^[0-9]+$ ]] || (( free_bytes < 64 * 1024 * 1024 * 1024 )); then
  for sdk in /usr/local/lib/android /usr/share/dotnet; do
    if [ -d "$sdk" ]; then sudo du -sh -- "$sdk"; fi
  done
  sudo rm -rf -- /usr/local/lib/android /usr/share/dotnet
else
  echo "At least 64 GiB available for the build; SDK cleanup is unnecessary."
fi
echo "Disk bytes after SDK cleanup"
df -B1 / /var/lib/docker

#!/usr/bin/env bash
set -euo pipefail
root=$(git rev-parse --show-toplevel)
printf '#!/usr/bin/env bash\nexec "%s/scripts/check_no_secrets.sh"\n' "$root" > "$root/.git/hooks/pre-commit"
chmod +x "$root/.git/hooks/pre-commit"
echo "pre-commit hook installed"

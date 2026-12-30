#!/usr/bin/env bash
# The Liquid include reads all posts during the site build. Only enumerate months here.
set -euo pipefail
case "${1:-}" in
    "") include_remote=false ;;
    --include-published) include_remote=true ;;
    *) echo 'usage: pages-language-index.sh [--include-published]' >&2; exit 2 ;;
esac

post_names() {
    local path
    for path in docs/_posts/*; do
        if [[ -f "$path" ]]; then
            printf '%s\n' "$path"
        fi
    done
    if "$include_remote"; then
        local refs
        refs=$(git ls-remote --heads origin refs/heads/gh-pages)
        if [[ -n "$refs" ]]; then
            git fetch --filter=blob:none --depth=1 origin gh-pages >&2
            git ls-tree --name-only -r FETCH_HEAD -- _posts
        fi
    fi
}

dest=docs/lang-index
mkdir -p "$dest"
post_names | awk -F/ '
    $NF ~ /^[0-9]{4}-(0[1-9]|1[0-2])-[0-9]{2}-.+[.](md|markdown|html)$/ {
        print substr($NF, 1, 7)
    }
' | LC_ALL=C sort -u | while IFS= read -r period; do
    cat > "$dest/$period.json" <<PAGE
---
layout: null
permalink: /lang-index/$period.json
---
{% include language-index.json month="$period" %}
PAGE
done

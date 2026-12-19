#!/usr/bin/env bash
# Install the Librarian on Debian (12/13) or Ubuntu, including 4 GB machines such as old Chromebooks
# running Linux natively.  Run as a normal user with sudo rights, from the repository folder:
#
#     bash scripts/install-debian.sh
#
# Then start everything with:   ~/librarian/start.sh      and open http://localhost:8000
#
# Options (environment variables):
#   LIBRARIAN_HOME=~/librarian   where models, ZIM files and the build go
#   WITH_WIKIPEDIA=1             download a small Wikipedia selection (~300 MB); 0 to skip
#   SAMPLE_SHELF=general         sample documents for the shelf:
#                                  general   - The Elements of Style (public domain) as a worked example
#                                  scripture - the KJV Bible and Augustine's Confessions (enables Bible references)
#                                  none      - start with an empty shelf
#   SKIP_APT=1                   don't install system packages (already installed)
set -euo pipefail

REPO="$(cd "$(dirname "$0")/.." && pwd)"
HOME_DIR="${LIBRARIAN_HOME:-$HOME/librarian}"
MODEL_URL="https://huggingface.co/unsloth/Qwen3-1.7B-GGUF/resolve/main/Qwen3-1.7B-Q4_K_M.gguf"
MODEL="$HOME_DIR/models/Qwen3-1.7B-Q4_K_M.gguf"
WIKI_ZIM="wikipedia_en_top_mini_2026-09.zim"
WIKI_URL="https://download.kiwix.org/zim/wikipedia/$WIKI_ZIM"

say() { printf '\n==> %s\n' "$*"; }
mkdir -p "$HOME_DIR"/{models,zim}

avail_gb=$(df -Pk "$HOME_DIR" | awk 'NR==2{print int($4/1024/1024)}')
[ "$avail_gb" -ge 4 ] || { echo "Need about 4 GB free disk space in $HOME_DIR (have ${avail_gb} GB)."; exit 1; }

if [ "${SKIP_APT:-0}" != 1 ]; then
  say "Installing system packages (python3, kiwix-tools, build tools, OpenSSL headers)"
  sudo apt-get update -qq
  sudo apt-get install -y -qq python3 python3-venv kiwix-tools build-essential cmake git curl libssl-dev
fi

say "Building llama.cpp (15-40 minutes on a small machine; keep it plugged in)"
if [ ! -x "$HOME_DIR/llama.cpp/build/bin/llama-server" ]; then
  [ -d "$HOME_DIR/llama.cpp" ] || git clone --depth 1 -q https://github.com/ggml-org/llama.cpp "$HOME_DIR/llama.cpp"
  cmake -S "$HOME_DIR/llama.cpp" -B "$HOME_DIR/llama.cpp/build" -DCMAKE_BUILD_TYPE=Release \
        -DLLAMA_CURL=OFF -DLLAMA_BUILD_TESTS=OFF >/dev/null
  # -j1 keeps the build within 4 GB of memory
  cmake --build "$HOME_DIR/llama.cpp/build" -j"${BUILD_JOBS:-1}" --target llama-server >/dev/null
fi

say "Downloading the model (Qwen3 1.7B, ~1.1 GB)"
[ -s "$MODEL" ] || { curl -L --fail --progress-bar -o "$MODEL.part" "$MODEL_URL" && mv "$MODEL.part" "$MODEL"; }

if [ "${WITH_WIKIPEDIA:-1}" = 1 ] && [ ! -s "$HOME_DIR/zim/$WIKI_ZIM" ]; then
  say "Downloading a small Wikipedia selection (~300 MB)"
  curl -L --fail --progress-bar -o "$HOME_DIR/zim/$WIKI_ZIM.part" "$WIKI_URL" && mv "$HOME_DIR/zim/$WIKI_ZIM.part" "$HOME_DIR/zim/$WIKI_ZIM"
fi

say "Setting up Python environment (optional web search via ddgs)"
python3 -m venv "$HOME_DIR/venv"
"$HOME_DIR/venv/bin/pip" install -q --upgrade pip >/dev/null
"$HOME_DIR/venv/bin/pip" install -q ddgs >/dev/null || echo "  (ddgs not installed; web search will be off)"

SAMPLE="${SAMPLE_SHELF:-general}"
tmp=$(mktemp -d)
if [ "$SAMPLE" = general ] && [ ! -e "$REPO/shelf/writing/elements-of-style.md" ]; then
  say "Importing a sample document (The Elements of Style, public domain)"
  curl -sL --fail -o "$tmp/eos.txt" https://www.gutenberg.org/cache/epub/37134/pg37134.txt
  python3 "$REPO/tools/import_text.py" "$tmp/eos.txt" "$REPO/shelf/writing/elements-of-style.md" \
      --title "The Elements of Style (Strunk, 1918)" --source "Project Gutenberg ebook #37134" \
      --source-url https://www.gutenberg.org/ebooks/37134 --license "Public domain (US)" \
      --freshness evergreen --refs "Elements of Style"
elif [ "$SAMPLE" = scripture ] && [ ! -d "$REPO/shelf/scripture/kjv" ]; then
  say "Importing sample texts (KJV Bible, Augustine's Confessions)"
  curl -sL --fail -o "$tmp/kjv.txt" https://www.gutenberg.org/cache/epub/10/pg10.txt
  curl -sL --fail -o "$tmp/confessions.txt" https://www.gutenberg.org/cache/epub/3296/pg3296.txt
  python3 "$REPO/tools/import_kjv.py" "$tmp/kjv.txt" "$REPO/shelf/scripture/kjv"
  python3 "$REPO/tools/import_gutenberg_book.py" "$tmp/confessions.txt" "$REPO/shelf/fathers/augustine-confessions.md" \
      --title "Confessions (Augustine, tr. E. B. Pusey)" --ref Confessions --ebook 3296
  [ -e "$REPO/librarian.json" ] || echo '{"reference_schemes": ["bible"]}' > "$REPO/librarian.json"
fi
rm -rf "$tmp"
mkdir -p "$REPO/shelf"

say "Writing start script"
cat > "$HOME_DIR/start.sh" <<EOF
#!/usr/bin/env bash
# Starts the three services. Ctrl+C stops them all.
trap 'kill 0' EXIT
"$HOME_DIR/llama.cpp/build/bin/llama-server" -m "$MODEL" -t \$(nproc) -c 3072 -np 1 \\
    --host 127.0.0.1 --port 8080 >"$HOME_DIR/llama.log" 2>&1 &
if ls "$HOME_DIR"/zim/*.zim >/dev/null 2>&1; then
  kiwix-serve --address 127.0.0.1 --port 8090 "$HOME_DIR"/zim/*.zim >"$HOME_DIR/kiwix.log" 2>&1 &
fi
echo "Waiting for the model to load..."
until curl -s http://127.0.0.1:8080/health | grep -q ok; do sleep 1; done
cd "$REPO" && exec "$HOME_DIR/venv/bin/python" -m librarian serve "\$@"
EOF
chmod +x "$HOME_DIR/start.sh"

say "Done."
echo "Start the Librarian:   $HOME_DIR/start.sh"
echo "Then open:             http://localhost:8000"
echo "Add ZIM files to $HOME_DIR/zim/ and your own documents to $REPO/shelf/ at any time."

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
#   GPU=cuda                     build for an NVIDIA graphics card (needs the NVIDIA driver working, so that
#                                nvidia-smi runs) and use the larger 8B model; much faster answers
#   MODEL_SIZE=1.7B              which Qwen3 model to use: 0.6B, 1.7B, 4B or 8B
#                                (default 1.7B, or 8B with GPU=cuda; 8B needs about 7 GB of graphics memory)
set -euo pipefail

REPO="$(cd "$(dirname "$0")/.." && pwd)"
HOME_DIR="${LIBRARIAN_HOME:-$HOME/librarian}"
GPU="${GPU:-}"
case "$GPU" in ""|cpu) GPU=cpu ;; cuda) ;; *) echo "GPU must be 'cuda' or empty (got '$GPU')."; exit 1 ;; esac
if [ "$GPU" = cuda ]; then SIZE="${MODEL_SIZE:-8B}"; else SIZE="${MODEL_SIZE:-1.7B}"; fi
case "$SIZE" in 0.6B|1.7B|4B|8B) ;; *) echo "MODEL_SIZE must be 0.6B, 1.7B, 4B or 8B (got '$SIZE')."; exit 1 ;; esac
MODEL_URL="https://huggingface.co/unsloth/Qwen3-$SIZE-GGUF/resolve/main/Qwen3-$SIZE-Q4_K_M.gguf"
MODEL="$HOME_DIR/models/Qwen3-$SIZE-Q4_K_M.gguf"
WIKI_ZIM="wikipedia_en_top_mini_2026-09.zim"
WIKI_URL="https://download.kiwix.org/zim/wikipedia/$WIKI_ZIM"

say() { printf '\n==> %s\n' "$*"; }
mkdir -p "$HOME_DIR"/{models,zim}

need_gb=4; [ "$SIZE" = 4B ] && need_gb=6; [ "$SIZE" = 8B ] && need_gb=8
[ "$GPU" = cuda ] && need_gb=$((need_gb + 2))
avail_gb=$(df -Pk "$HOME_DIR" | awk 'NR==2{print int($4/1024/1024)}')
[ "$avail_gb" -ge "$need_gb" ] || { echo "Need about $need_gb GB free disk space in $HOME_DIR (have ${avail_gb} GB)."; exit 1; }

if [ "$GPU" = cuda ]; then
  command -v nvidia-smi >/dev/null && nvidia-smi -L >/dev/null 2>&1 || {
    echo "GPU=cuda needs the NVIDIA driver working first (nvidia-smi must run)."
    echo "On Debian: enable the non-free section, then  sudo apt install nvidia-driver  and reboot."
    exit 1; }
  say "Graphics card: $(nvidia-smi --query-gpu=name,memory.total --format=csv,noheader | head -1)"
elif ! grep -qw avx2 /proc/cpuinfo; then
  say "Warning: this CPU lacks AVX2, so answers will be very slow (minutes, or time out)."
  echo "    It works well as a client instead: run the Librarian on a faster machine and open"
  echo "    http://THAT-MACHINE:8001 here.  Press Ctrl+C within 15 seconds to stop."
  sleep 15
fi

if [ "${SKIP_APT:-0}" != 1 ]; then
  say "Installing system packages (python3, kiwix-tools, build tools, OpenSSL headers)"
  sudo apt-get update -qq
  sudo apt-get install -y -qq python3 python3-venv kiwix-tools build-essential cmake git curl libssl-dev
  if [ "$GPU" = cuda ]; then
    say "Installing the CUDA toolkit (large download, about 3 GB)"
    # nvidia-cuda-toolkit-gcc gives nvcc a compiler version it supports (cuda-gcc / cuda-g++)
    sudo apt-get install -y -qq nvidia-cuda-toolkit nvidia-cuda-toolkit-gcc || {
      echo "Could not install nvidia-cuda-toolkit. On Debian, enable the contrib and non-free sections"
      echo "(in /etc/apt/sources.list.d/debian.sources), run  sudo apt update  and try again."; exit 1; }
  fi
fi

BUILD="$HOME_DIR/llama.cpp/build"
# Rebuild if llama-server was built for a different target (for example CPU before, GPU=cuda now)
if [ -x "$BUILD/bin/llama-server" ] && [ "$(cat "$BUILD/.librarian-target" 2>/dev/null || echo cpu)" != "$GPU" ]; then
  say "llama.cpp was built for a different target; rebuilding for $GPU"
  rm -rf "$BUILD"
fi
# About one compile job per 3 GB of memory (one job on a 4 GB machine); BUILD_JOBS overrides
mem_gb=$(awk '/MemTotal/{print int($2/1024/1024)}' /proc/meminfo)
jobs=$(( mem_gb / 3 )); [ "$jobs" -ge 1 ] || jobs=1; [ "$jobs" -le "$(nproc)" ] || jobs=$(nproc)
jobs="${BUILD_JOBS:-$jobs}"
if [ "$GPU" = cuda ]; then
  say "Building llama.cpp with CUDA (10-30 minutes; $jobs job(s))"
else
  say "Building llama.cpp (15-40 minutes on a small machine; keep it plugged in; $jobs job(s))"
fi
if [ ! -x "$BUILD/bin/llama-server" ]; then
  [ -d "$HOME_DIR/llama.cpp" ] || git clone --depth 1 -q https://github.com/ggml-org/llama.cpp "$HOME_DIR/llama.cpp"
  flags=(-DCMAKE_BUILD_TYPE=Release -DLLAMA_CURL=OFF -DLLAMA_BUILD_TESTS=OFF)
  if [ "$GPU" = cuda ]; then
    # 'native' compiles only for the card in this machine, which keeps the build short
    flags+=(-DGGML_CUDA=ON -DCMAKE_CUDA_ARCHITECTURES=native)
    command -v cuda-g++ >/dev/null && flags+=(-DCMAKE_CUDA_HOST_COMPILER=cuda-g++)
    # nvcc 12.4 does not know the AMX builtins in GCC 13.3+ headers (Debian 13); llama.cpp's CUDA code
    # never uses AMX, so skip that header when nvcc reads host code
    flags+=(-DCMAKE_CUDA_FLAGS=-D_AMXTILEINTRIN_H_INCLUDED)
  fi
  cmake -S "$HOME_DIR/llama.cpp" -B "$BUILD" "${flags[@]}" >/dev/null
  cmake --build "$BUILD" -j"$jobs" --target llama-server >/dev/null
  echo "$GPU" > "$BUILD/.librarian-target"
fi

say "Downloading the model (Qwen3 $SIZE, ~$(case $SIZE in 0.6B) echo 0.4;; 1.7B) echo 1.1;; 4B) echo 2.5;; 8B) echo 5.0;; esac) GB)"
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

if [ "$GPU" = cuda ]; then
  # Whole model on the graphics card, and a longer context (it fits in the card's memory)
  LLAMA_OPTS="-ngl 99 -c 8192"
else
  LLAMA_OPTS="-c 3072"
fi

say "Writing start script"
cat > "$HOME_DIR/start.sh" <<EOF
#!/usr/bin/env bash
# Starts the three services. Ctrl+C stops them all.
trap 'kill 0' EXIT
"$HOME_DIR/llama.cpp/build/bin/llama-server" -m "$MODEL" -t \$(nproc) $LLAMA_OPTS -np 1 \\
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

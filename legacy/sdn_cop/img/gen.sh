#!/bin/bash
export PATH=$HOME/.local/tiiny/bin:$PATH
cd /tmp/sdn_cop/img
while IFS=$'\t' read -r name prompt; do
  [ -s "$name.png" ] && continue
  s=$(date +%s)
  timeout 900 tiiny run image -m Tongyi-MAI/Z-Image-Turbo --size 832:1280 -o "$name.png" -p "$prompt" >/dev/null 2>&1
  if [ -s "$name.png" ]; then echo "OK $name $(( $(date +%s)-s ))s"; else echo "FAIL $name"; fi
done < prompts.tsv
echo DONE

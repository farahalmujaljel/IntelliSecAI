#!/bin/bash
# watchdog: restart pass2b if no shard written for 4 minutes; stop when all done
cd /private/tmp/claude-501/s/180122347255/scratchpad/roadeval
while true; do
  ../venv/bin/python -u pass2b.py 2>&1 | grep --line-buffered -v -i -E "deprec|alternative|s.read" >> pass2b.log &
  start=$(date +%s)
  while sleep 20; do
    if grep -q "^done" pass2b.log; then
      if ! grep -q "todo 0" pass2b.log; then sed -i '' 's/^done/finished-pass/' pass2b.log; break; else echo ALLDONE >> pass2b.log; exit 0; fi
    fi
    last=$(ls -t shards/*.pkl 2>/dev/null | head -1); ref=$start
    [ -n "$last" ] && m=$(stat -f %m "$last") && [ $m -gt $ref ] && ref=$m
    age=$(( $(date +%s) - ref ))
    if [ $age -gt 240 ] && [ -n "$(pgrep -f 'venv/bin/python -u pass2b.py')" ]; then echo "WATCHDOG restart (stall ${age}s)" >> pass2b.log; pkill -f 'venv/bin/python -u pass2b.py'; sleep 3; break; fi
  done
done

#!/bin/bash
# Makes the spoken clips for tests/listening.js, with Mac voices, in Beluga's library folder. Delete that folder after the test.
#   tests/clips.sh
D="$HOME/Library/Application Support/Beluga/library/_test"
mkdir -p "$D"
cp "$(dirname "$0")"/{listening,humming}.js "$D/"
cd "$D" || exit 1
clip() {
  say -v "$2" -o "$1.aiff" "$3" && afconvert -f WAVE -d LEI16@16000 -c 1 "$1.aiff" "$1.wav" && rm "$1.aiff"
}
clip heard-chat Samantha "I watched a really nice film last night."
clip heard-lunch Alex "Are you coming to lunch with us on Friday? We should try that new place."
clip heard-change Samantha "Actually, make that two cartons of oat milk."
clip heard-stop Samantha "Stop."
clip heard-scissors Samantha "Scissors! Yes!"
clip heard-enough Samantha "Okay, let's stop."
clip heard-ask Samantha "Open Notes and write, my voice works."
ls

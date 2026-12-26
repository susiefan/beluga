---
name: tune-vocals-in-logic-pro
description: Fixes the pitch of a single sung or hummed recording with Flex Pitch in Logic Pro while keeping it natural. Use for requests such as "tune my singing", "fix the pitch of this recording" or "use Flex Pitch on this vocal".
license: MIT
metadata:
  title: Tune vocals in Logic Pro
  start: Tune the pitch of my singing recording in Logic Pro and keep it sounding natural.
  ask: Which recording of a single sung or hummed voice should be tuned?
  apps: Logic Pro
  author: alya-in-tech
---

# Tune vocals in Logic Pro

## Goal
The recording is in tune but still sounds like a person singing, with its slides and vibrato intact.

## Steps
Before you start: get the path of the recording. It must be a single sung or hummed voice, because Flex Pitch can't handle chords. Make a copy of the file and work only on the copy. Run check_pitch (the pitch-measuring tool) on the copy and note which notes are off, by how much, and how many. Have Logic Pro open.

1. In Logic Pro, press Shift+Cmd+N for a new project. If it asks to close the open project, click **Don't Close**.
2. In the new track dialog, choose one audio track and click **Create**.
3. Double-click the title bar of the Tracks window.
4. Press Shift+Cmd+I to import audio. Press Shift+Cmd+G, type the copy's full path, press Return, then press Return again to import.
5. Press Cmd+F to show Flex. With the Tracks area focused, press E to open the audio editor below.
6. Click the Flex mode pop-up (it starts as **Flex Time - Monophonic**) and choose **Flex Pitch**. Logic then finds the notes.
7. Turn on the editor's own Flex button (**Show/Hide Flex**). If the editor shows only a waveform, this is why.
8. Drag the top of the editor up to make it taller. Scroll until you see the sung notes. Blocks far down low between phrases are room rumble, not singing.
9. Click in the editor's Track contents, then press Cmd+A to select every note.
10. Drag the **Pitch Correction** slider (it starts at 0.0) to about 80.
11. If an important long note is still off, right-click only that note block and choose **Set to Perfect Pitch**. **Set to Original Pitch** undoes it. Press Escape to close a menu opened in the wrong place. For a note almost halfway between two pitches, choose the pitch as described under "How to decide".
12. Click the track name (**Audio 1**) to select the track, then press Cmd+E to export it.
13. In the **Custom** text field ("Enter custom text here"), type ` tuned` so the name differs.
14. Press Shift+Cmd+G, type the folder that holds the copy, press Return, then click **Export**.
15. Run check_pitch on the exported file and compare it with the first measurement. You are not finished yet.
16. List the notes 0.2 seconds or longer that are still more than 25 cents off, or that got worse.
17. For each note on the list, find its block: check the tempo in the display, then work out the bar from the note's time (at 120 BPM, bar = seconds / 2 + 1). Scroll to it and click the block once, so small dots appear.
18. If the note was closer before the overall correction, right-click it and choose **Set to Original Pitch**. Skip step 19 for that note.
19. Otherwise, drag the **top middle dot (Fine Pitch)** straight up to raise the note or down to lower it, by the measured amount. Never drag the **bottom middle dot (Vibrato)**. Hover on a dot to read its name and value, and use look_closer to zoom in because the dots are small. Let go only when you reach the amount. Hover on the dot again to read the new value, and press Cmd+Z if it's wrong.
20. Export again as in steps 12–14, over the same ` tuned` file.
21. Run check_pitch on the new export and compare it with the earlier measurements. Stop after this second round.

## How to decide
- Use Flex Pitch, not Flex Time. Flex Time is for timing.
- Use about 80 Pitch Correction, not 100. 100, or flattening the vibrato, sounds robotic.
- Keep the little slides and vibrato shown by the line inside each block.
- Don't fix notes shorter than about 0.2 seconds. They are slides into the next note.
- When a note is about 45–50 cents off, almost between two pitches, don't trust the snap. Judge from the notes around it and the key: pick the pitch that belongs to the scale the rest of the melody uses, and that makes the smaller, smoother step from its neighbours. If both pitches still fit, leave the note as sung and tell the user which note it is and at what time, so they can decide by ear.
- Fix single notes only after the overall correction, and only important long ones that are still off.
- A second round is needed because the overall correction averages a slide and the held part as one note, so some held notes end up worse.
- In the second round, fix the listed notes of 0.2 seconds or longer. Halfway notes left as sung stay that way.
- Fine Pitch amount: move the note by what check_pitch measured, in the opposite direction. If it says -35 cents, raise it 35.
- The Fine Pitch drag is long, about 45 screenshot pixels for 10 cents. The pointer may leave the editor.
- The dot positions (Fine Pitch on top, Vibrato at the bottom) depend on the Logic version, so hover to confirm the name.
- The editor may show a note an octave lower than check_pitch does. That doesn't matter.
- Two rounds are enough. Whatever is still off after that, tell the user the times.

## Check
- Most notes are within 25 cents, and those left outside are short slides, halfway notes left as sung for the user to decide, or notes still off after two rounds.
- The exported file is beside the copy under a different name.
- Tell the user how many notes of 0.2 seconds or longer were off before and after (leave shorter ones out, since they are slides). Give the times of any notes still off, name any halfway notes left as sung with their times, and ask them to listen, because the ear decides.

## Never
- Never change or overwrite the original recording.
- Don't close the project that was already open. It isn't yours to close.
- Don't push everything to 100 or flatten the vibrato to improve the numbers.

## Example
Request: "Tune my humming in the recording 'Sample song.wav'."

Result: A copy is tuned and exported beside it with " tuned" in the name. The reply says, for example, "6 longer notes were off before and 1 after. The note at 0:12 is halfway between two pitches, so I left it as sung. Please listen and decide."

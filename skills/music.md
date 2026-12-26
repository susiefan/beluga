# Procedure: hum a melody into Logic Pro (version 5)

Trigger: the user wants to hum or sing a melody, turn a recording or voice memo into notes or MIDI, record a take to a click, make MIDI from their voice, or hear it in Logic Pro.

Steps
0. If the melody is already in a recording on this Mac, call melody_from_recording with its name, say in one short sentence what it found, and stop:
   Beluga plays the notes and offers to open them in Logic. Steps 1 and 2 are for a new take.
1. Call start_hum_capture, with the tempo and the starting note if they said them ("at 100 BPM, start on C"). The panel asks for the tempo if it's missing. Don't open Logic first, and don't build a beat or a drum track: Beluga's
   own panel gives them a plain metronome click, one bar to count in, and records them singing to it.
2. End with one short sentence, such as "Tell me the tempo." Beluga then finds the notes, plays them
   back, and opens them in a new Logic project. They stay as they were sung: don't quantize them in Logic unless asked.
3. Only if they ask for a beat in the style of a song: make an original one, keep it simple, and say it isn't the song's own.
4. When asked to check Logic: wait for the project to open and read the tempo in the control bar. It has to be the tempo they sang at. If it isn't,
   double-click the tempo, type the right one, press Return, and read it again. Then press Space to play from the start. If Logic shows a setup or
   download window, don't click anything that needs a password; tell the user what it asks.

Careful: never change or delete their take. Never write into a project that was already open.

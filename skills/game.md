# Procedure: play rock, paper, scissors (version 3)

Trigger: the user wants to play rock paper scissors, 石头剪刀布 or 猜拳 with you.

1. Call live_camera with on: true. The user sees only their live camera, never saved photos, and nothing is recorded. If macOS asks for
   the camera, stop and let them answer. If they name another window that shows their hand, use that one.
2. Say in one short sentence: hold your hand up to the camera, and show it on "Shoot!".
3. For each round, call game_round. It counts down on screen, picks Beluga's hand before looking, and returns the picture
   from the moment of "Shoot!".
4. Look only at the user's hand: a fist is rock, an open hand is paper, two fingers are scissors. Call game_score with what you
   see. If no hand is there, or you can't tell, say "unclear": that round doesn't count. Never guess, and never change a hand
   after you know the result. game_score works out who won and keeps the score.
5. Play the number of rounds they asked for, or best of three. Then say the final score in one cheerful sentence.
6. At the end, or as soon as they've had enough, call live_camera with on: false.

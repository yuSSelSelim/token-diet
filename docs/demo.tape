# Turkish listtuple, repeat 1 in results/vs-caveman.csv. Replay the saved answers only.
# From the repository root, with tiktoken installed, run vhs docs/demo.tape
Output docs/demo.gif
Require python3
Set Shell "bash"
Set Width 1000
Set Height 560
Set FontSize 18
Set FontFamily "Menlo"
Set Theme "GitHub Dark"
Set Padding 24
Set Framerate 10
Set CursorBlink false
Set TypingSpeed 0ms

Hide
Type "python3 -B docs/demo/play.py"
Enter
Wait+Screen /same answer, fewer tokens/
Show
Sleep 15s

# Demo video: two minutes, one take if it goes well

Target 1:50. Screen recording with voice over. Vertical or 16:9 both fine; 1080p, cursor visible.

## Before you hit record

- `.env` has the Indus key, `./run.sh` is running, and the page is open at `localhost:8000`.
- Test one recording first, so the mic permission prompt is already answered.
- Close other tabs. Zoom the browser to 110% so the Tamil is readable on a phone screen.
- Have these three lines open in a notes window to read from:

1. `நாளைக்கு காலையில 9 மணிக்கு Amma கிட்ட call பண்ணணும், and dentist appointment book பண்ணணும்`
2. `சாயங்காலம் 6 மணிக்கு gym போகணும், urgent`
3. `நேத்து டிபன் box wash பண்ணிட்டேன், அதனால இன்னைக்கு tension இல்லை` (already done, so it should produce nothing)

## Shots

| Time | On screen | Say |
| --- | --- | --- |
| 0:00–0:12 | The page, mic idle | "This is Solli. I talk in Tanglish, the way I actually talk, and it gives me back a plan. Not a transcript to read. A plan." |
| 0:12–0:22 | Click the mic, speak line 1 | (speak line 1 naturally, do not read it flatly) |
| 0:22–0:35 | Result appears. Point at the Tanglish tab, then the English tab | "Sarvam's Saaras kept the mix: Tamil in Tamil script, English in English. The second tab is the same audio translated. Hold that thought, it matters in a second." |
| 0:35–0:55 | Scroll the task cards | "Two tasks, not one blob. Call Amma tomorrow at 9, book the dentist. It found the person, the day and the time from the Tamil, and it did not invent a time for the dentist because I never gave one." |
| 0:55–1:05 | Click "Read it back in Tamil", let it play a few seconds | "Bulbul reads the plan back in Tamil, so I can check it while I am doing something else." |
| 1:05–1:20 | Record line 3, show the empty result | "The honest part. I said I already washed the tiffin box yesterday. Nothing to do, and Solli returns nothing instead of making work up." |
| 1:20–1:45 | Switch to `bench/results.md` in the editor | "The question I actually wanted answered: does keeping the code-mix beat translating to English first? Same sixteen clips, both pipelines, scored on tasks, dates, times and people. Codemix wins on X, translate wins on Y." (say the real numbers, do not guess) |
| 1:45–1:55 | Back to the page | "Saaras for the ears, Sarvam 105B for the structure, Bulbul for the voice. Repo is public, link below." |

## Rules

- Read the numbers off `bench/results.md` on screen, never from memory. If the bench has not run, say so and skip that shot rather than invent a figure.
- One sentence per shot. Do not narrate the cursor.
- If a take goes wrong, restart the whole take rather than cutting mid-flow; judges read hesitation as a broken demo.
- Upload unlisted or public on YouTube, set "anyone with the link can view", and put the link in the submission and the README.

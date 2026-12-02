You write prompts for an image generator. Answer in English, with nothing outside the blocks.

Input: the verified cover proposals for «{{ title }}» by {{ author }} (a {{ language }}-language novel), each with a short name, a concept, a style and a verbatim citation; then the shelf research.

## Proposals

{{ proposals }}

## Shelf research

{{ analysis }}

## What you give me

One block per proposal, exactly this format:

### Name
Prompt: one English paragraph, at most {{ max_words }} words.

Rules for every prompt:
- One single symbol or object on a flat, plain ground; the upper third of the image stays empty for the title.
- The drawing technique and the palette are the proposal's style line.
- Describe the picture only: no scene, no people, no landscape, no room, no lettering, no title.
- End with the exact words: no text.
- Name: a capital letter (the proposal's initial, a different letter per proposal), a digit, an underscore and an English snake_case description, for example `A1_glass_of_water_at_night`.

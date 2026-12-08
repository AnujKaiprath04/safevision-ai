# Conference paper (IEEE, 6 pages)

`main.tex` is the 6-page IEEEtran version of the paper draft, with `refs.bib` (all entries checked on
8 Dec 2026). Red **[PENDING: …]** marks need the Colab run, real footage or the user study; uncomment
`\finaltrue` before submitting so a forgotten one stops the build.

Build locally with `latexmk -pdf main.tex`, upload the folder to Overleaf, or push a branch named
`paper/<anything>`: `.github/workflows/paper.yml` builds it, prints the page count and keeps the PDF.

# Shift handover: number validator mutation test

21 eight-hour shifts of synthetic demo incidents (189 incidents). The template notes contain 449 numbers; the validator flagged 0 of the 21 clean notes (false alarms). Each number was then corrupted one at a time. 95 % bootstrap intervals by shift.

| Corruption | Mutants | Caught | Detection rate [95% CI] |
| --- | --- | --- | --- |
| Off by one (miscount) | 449 | 217 | 0.483 [0.43, 0.54] |
| Times ten (digit slip) | 449 | 286 | 0.637 [0.59, 0.68] |
| Invented number | 449 | 449 | 1.000 [1.00, 1.00] |
| Real number, wrong place | 449 | 0 | 0.000 [0.00, 0.00] |

The validator checks that every number is one the facts allow; it does not check which fact a number is attached to. So invented numbers and digit slips are caught, miscounts are caught unless the wrong count happens to equal another fact (common with small counts), and a real number in the wrong place is never caught. The structured fields shown beside the note (counts, open-incident table) come straight from the database, so they do not depend on the note.

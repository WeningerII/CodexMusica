# Typed-word search: the strings nobody has read yet

This is a working branch. Do not merge it into main.

Every line number points at main 931ec8123. Its tree is the same as the tree of main 8f9a62a93, which this branch starts from, except for one auto-publish commit under `library/code/`.

## What is already done

`REPORT.md` holds what has been found so far, by file. That covers:

- every unmarked typed word or line found;
- what is already marked as kept;
- copied text, names and placeholders;
- the limits of the search.

Do not list those places again.

## Your part

Each team member has one part, of about 1,930 strings:

| Part | Who | Files |
|---|---|---|
| `part-bb8.tsv` | BB8 | all of mcp/ (1,499 strings), then the first scripts/ files (444) |
| `part-jony.tsv` | Jony | the middle of scripts/ (1,926 strings) |
| `part-don.tsv` | Don | lyric-harness/ (1,821 strings), tests/ (84), the last scripts/ files (16) and prototype/ (7) |

Each row is a string from a test, check or fixture file that no one has read by hand. The columns are:

- `file`: the path.
- `line`: the line number.
- `string`: the string.
- `source`: where the row came from, one of these values:

| `source` value | What it means |
|---|---|
| `pass1` | A string made only of words. It is not a docstring or a message, and the shipped program code does not use it. I scored it as program text and did not read it. |
| `pass3-low` | A string of three or more words that the program code also uses, and that scored as program text. |
| `-identshaped` (added to either value) | One token with `-`, `:`, `.`, `/`, `(` or an inner capital, so most likely an id, key or file name. You can skim these fast, but a hyphenated word such as `re-sign` can still be a typed word. |
| `-nearmark` (added to either value) | Within 12 lines of a "KEPT TYPED" or "STUCK" comment. Check whether the mark covers it. |

## What to push back

Push your sorted file to this same branch as `docs/typed-word-search/sorted-<name>.tsv`, for example `sorted-bb8.tsv`.

Use the same rows, with two columns added:

- `verdict`: one of the values below.
- `reason`: one line, needed only when the call is not obvious.

| `verdict` | Use it for |
|---|---|
| `typed` | A typed word or line still in a test: song text someone wrote, or a word picked for its sound, such as a rhyme pair, a stress example or a test draft line. |
| `copied` | Copied from a published work or from the collection. |
| `name` | A person's name, a band name or a title. |
| `marked` | Typed, but under a comment that says it stays typed. |
| `non-English` | Typed, but not English. These are left alone, as the owner ruled. |
| `not` | Not one: a test name, a message, a label, an id, an option name, a field name or a placeholder such as `x`, `zqx` or a number word. |

When in doubt between `typed` and `not`, choose `typed` and give the reason.

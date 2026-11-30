# Hinglish address terms (F23)

`hinglish_address_terms.csv` maps words people use in Indian addresses, written in Roman letters
(Hinglish) or Devanagari, to English meanings. Words with the same meaning share a `group_id`, so
`gali`, `galli` and `gully` are one group (`lane`), and `mohalla`, `muhalla` and `basti` are one
group (`neighbourhood`).

| Column | Meaning |
| :--- | :--- |
| `group_id` | Words that mean the same thing share it |
| `category` | `street`, `locality`, `place`, `dwelling`, `floor`, `relation`, `direction`, `landmark`, `admin`, `descriptor`, `misc` |
| `english` | The English meaning of the group |
| `term` | One spelling or variant, lower case |
| `script` | `roman` or `devanagari` |
| `note` | Usage hint, may be empty |

**Status: first draft, written by an AI assistant, not yet reviewed by a native speaker.** Spellings
in Roman letters are not standardised, so many variants are listed on purpose. Before it is used to
train a model or to change the parser, a Hindi speaker on the team should go through it and
mark wrong or missing rows. Terms such as `dak`, `po` and `phatak` appear in more than one group
and need the words around them to decide.

Not wired into the parser yet. Next steps: use it to expand words before parsing, then measure
on a set of real Hinglish addresses (see `data/eval/README.md`).

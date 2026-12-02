# Source provenance

Every document in the knowledge base is a **public record published by the National Archives of
Singapore (NAS)**, an institution of the National Library Board. The text stored in
`backend/data/corpus/` is extracted verbatim from the downloaded original; nothing is paraphrased,
reconstructed, summarised or generated.

The machine-readable manifest is [`backend/data/sources.json`](../backend/data/sources.json), and
the original files are committed under `backend/data/raw/`.

## Documents

| # | `doc_id` | Title | Date | Venue | Publisher | Type | Original record |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `lky-1966-09-02-india-banquet` | State banquet speeches by Prime Minister Indira Gandhi and Prime Minister Lee Kuan Yew | 1966-09-02 | Rashtrapati Bhavan, New Delhi | Ministry of Culture, Singapore | Speech | [PDF](https://www.nas.gov.sg/archivesonline/data/pdfdoc/lky19660902.pdf) |
| 2 | `lky-1997-11-25-kwangtung` | Speech at the Singapore Kwangtung Hui Kuan 60th Anniversary Dinner | 1997-11-25 | Neptune Theatre, Singapore | Ministry of Information and the Arts | Speech | [HTML](https://www.nas.gov.sg/archivesonline/data/pdfdoc/1997112503.htm) |
| 3 | `lky-1999-12-28-sccci` | Speech at the Singapore Chinese Chamber of Commerce and Industry Millennium Celebration Dinner | 1999-12-28 | SCCCI, Singapore | Ministry of Information and the Arts | Speech | [HTML](https://www.nas.gov.sg/archivesonline/data/pdfdoc/1999122802.htm) |
| 4 | `lky-2005-04-04-lky-school` | Keynote address at the official opening of the Lee Kuan Yew School of Public Policy | 2005-04-04 | Shangri-La Hotel, Singapore | Ministry of Information, Communications and the Arts | Speech | [HTML](https://www.nas.gov.sg/archivesonline/data/pdfdoc/2005040401.htm) |
| 5 | `lky-2005-04-28-ethics` | Address at the Asian Strategy and Leadership Institute World Ethics and Integrity Forum 2005 | 2005-04-28 | Kuala Lumpur, Malaysia | Ministry of Information, Communications and the Arts | Speech | [HTML](https://www.nas.gov.sg/archivesonline/data/pdfdoc/2005042803.htm) |
| 6 | `lky-2005-06-02-mandarin` | Speech at the launch of *Keeping My Mandarin Alive* | 2005-06-02 | Suntec City, Singapore | Ministry of Information, Communications and the Arts | Speech | [HTML](https://www.nas.gov.sg/archivesonline/data/pdfdoc/2005060202.htm) |
| 7 | `lky-2005-09-16-bloomberg` | Interview with Bloomberg News (Part II) | 2005-09-16 | Singapore | Ministry of Information, Communications and the Arts | Interview | [HTML](https://www.nas.gov.sg/archivesonline/data/pdfdoc/2005091602.htm) |
| 8 | `lky-2006-10-19-smu-tate` | Tate Lecture Series address at Southern Methodist University | 2006-10-19 | Dallas, Texas | Ministry of Information, Communications and the Arts | Speech | [PDF](https://www.nas.gov.sg/archivesonline/data/pdfdoc/20061019990.pdf) |
| 9 | `lky-2007-09-04-lks-building` | Speech at the dedication ceremony for the Li Ka Shing Building | 2007-09-04 | Lee Kuan Yew School of Public Policy | Ministry of Information, Communications and the Arts | Speech | [HTML](https://www.nas.gov.sg/archivesonline/data/pdfdoc/2007090401.htm) |
| 10 | `lky-2009-05-11-better-india` | Speech at the launch of Narayana Murthy's *A Better India: A Better World* | 2009-05-11 | 1 Mei Chin Road, Singapore | Ministry of Information, Communications and the Arts | Speech | [HTML](https://www.nas.gov.sg/archivesonline/data/pdfdoc/20090519002.htm) |
| 11 | `lky-2009-07-01-caas` | Speech at the launch of the new CAAS and the Changi Airport Group | 2009-07-01 | Changi Airport Terminal 3 | Ministry of Information, Communications and the Arts | Speech | [HTML](https://www.nas.gov.sg/archivesonline/data/pdfdoc/20090708001.htm) |
| 12 | `lky-2010-09-01-nyt` | Interview with Seth Mydans of the New York Times and IHT | 2010-09-01 | Singapore | Ministry of Information, Communications and the Arts | Interview | [PDF](https://www.nas.gov.sg/archivesonline/data/pdfdoc/20100920006/transcript_of_minister_mentor_lee_kuan_yew.pdf) |

Total: 12 documents, approximately 22,200 words, 219 indexed passages.

## How the corpus was assembled

1. Documents were located through the NAS *Speeches and Press Releases* collection
   (<https://www.nas.gov.sg/archivesonline/speeches/>), filtering by speaker "Lee Kuan Yew".
2. Each record was downloaded from its canonical `nas.gov.sg/archivesonline/data/pdfdoc/...` URL and
   committed to `backend/data/raw/` so the corpus is reproducible without re-fetching.
3. `app/corpus.py` extracts text from HTML or PDF, repairs Windows-1252 mojibake and smart quotes,
   and strips archive boilerplate (press-release headers, "please check against delivery",
   navigation and footer text). A document that yields fewer than 150 words fails the build rather
   than being indexed half-empty.
4. `app/chunking.py` splits the cleaned text into ~900-character passages with 150 characters of
   overlap, never crossing a document boundary.

## Selection criteria

Included: primary records where Lee Kuan Yew is the speaker or interviewee; published by a
government or archival body; full text publicly accessible; covering a spread of themes (leadership,
governance, integrity, language, economics, geopolitics, infrastructure) and decades (1966–2010).

## Deliberately excluded

- **Copyrighted book text** — *The Singapore Story*, *From Third World to First* and *Hard Truths*
  are commercially published and are not reproduced.
- **Paywalled or licensed journalism** — no newspaper or magazine text beyond what NAS itself
  publishes as a transcript.
- **Unverifiable quotations** — widely circulated lines that cannot be traced to a primary record
  are not included, however famous they are.
- **Secondary commentary** — analyses *about* Lee Kuan Yew are out of scope; the corpus contains
  only his own documented words.

## Licence note

Each manifest entry carries the same licence note, surfaced in the UI next to every excerpt:

> Public record published by the National Archives of Singapore (National Library Board).
> Reproduced for non-commercial research and educational reference; copyright in the underlying
> speeches remains with the publisher.

This project is not affiliated with or endorsed by the National Library Board, the Government of
Singapore, or the Lee Kuan Yew family. If you intend to deploy it publicly or commercially, review
the terms of use at <https://www.nlb.gov.sg/main/Terms-of-Use> first.

## Adding a source

1. Download the original record into `backend/data/raw/`.
2. Add an entry to `backend/data/sources.json` with `doc_id`, `title`, `date` (ISO `YYYY-MM-DD`),
   `venue`, `publisher`, `source_type` (`speech` | `interview` | `article` | `statement` |
   `book-excerpt`), `url`, `license_note`, `topic` and `raw_file`.
3. Rebuild:

   ```powershell
   cd backend
   python -m app.cli ingest --rebuild
   ```

New passages are embedded with the same model, so they are immediately retrievable and citable.

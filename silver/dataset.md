# Public CV dataset for the silver scoring benchmark

- Name: Djinni Recruitment Dataset, English candidate profiles (lang-uk, Drushchak et al.)
- URL: https://huggingface.co/datasets/lang-uk/recruitment-dataset-candidate-profiles-english
- Source project: https://github.com/Stereotypes-in-LLMs/recruitment-dataset
- Revision: HF commit 86255174c6c3 (last modified 2024-06-02); fetched 2026-12-14.
- Licence: MIT (HF card metadata `license: mit`), not gated. MIT permits research use and redistribution of derived work if the notice is kept.
- Derived labels (our scores and bands) may be redistributed: MIT does not restrict derived works and the card adds no terms. The card asks publications to cite the Djinni paper.
- Do not redistribute the raw CV text. It stays out of the repo (gitignored under `.agents/local/`). Share row ids only.

## Content
- 210,250 rows, one split, all CV_lang = en. Real candidate profiles from the Djinni IT job board, posted 2020-2023, anonymised by the authors.
- Fields: Position, Moreinfo, Looking For, Highlights, Primary Keyword (role family), English Level, Experience Years (0-11), CV (concatenated profile text), CV_lang, id.
- Role families (Primary Keyword) include JavaScript, Java, .NET, Python, PHP, QA, QA Automation, Node.js, DevOps, iOS, Android, C++, Data Science, Data Engineer, Golang, Ruby, Flutter, plus Design, Project Manager, Sales, Marketing, Business Analyst, Recruiter, HR, Support.
- About 130,000 rows have a CV of at least 600 chars; about 75,000 of those are in SWE families.

## How we filtered
- Kept rows with 600 to 6,000 chars of CV text.
- SWE: 21 families (Java, Python, .NET, JavaScript, Node.js, Golang, Ruby, PHP, Scala, C++, SQL, iOS, Android, Flutter, Unity, DevOps, QA, QA Automation, Data Science, Data Engineer, Security). From these, dropped rows whose Position title looks like design, recruiting, management, support, sales, marketing or analyst work.
- Up to 140 random rows per family (seed 7): 2,940 SWE rows.
- Non-SWE for "wrong placement": up to 17 random rows from each of Design, Project Manager, Product Manager, Sales, Marketing, Business Analyst, Recruiter, HR, Support: 153 rows.
- Output: `.agents/local/silver/public_cvs.jsonl` (3,093 rows, gitignored). Script: `.agents/local/silver/tools/build.py`.

## Known limits
- Rows are profiles: the self-written summary and experience blurb. They have no structured job history, dates, employers or education. Median length is about 1,050 chars.
- Role family is the candidate's own self-selected keyword, so it is noisy. Seniority is only the Experience Years number (capped at 11, whole years).
- Skewed to Ukraine/Eastern Europe, 2020-2023. Many non-native English writers.
- Some profiles still contain phone numbers, URLs or handles (about 3-4% of rows each). Mask them before any use outside the local folder.
- Rows are sampled evenly per family, so family mix does not match the real market.

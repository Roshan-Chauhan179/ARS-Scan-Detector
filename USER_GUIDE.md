# User guide

ARS Scan Detector finds exact duplicate files and similar documents on your own computer. Nothing is uploaded.

1. **Scan Files**: add one or more folders (type the full path, or use *Browse for a folder* when the local agent is running). Optionally limit file types or exclude folders. Press *Start scan*. Whole drives and Windows system folders are refused. A folder inside another selected folder is scanned once. Press *Cancel scan* to stop; partial results are not kept as duplicates.
2. **Duplicates**: groups of files with identical content (SHA-256), largest savings first. Names do not matter; same name with different content is never a duplicate. One copy per group is suggested to keep. Select files, press *Review deletion*, read the list, tick the acknowledgement and confirm. Files go to the Recycle Bin only. A file that changed since the scan, is locked, or is the last copy is skipped.
3. **Similar Documents**: pick a scan and a minimum similarity (50% to 100%) and analyze. The app reads TXT, MD, CSV, LOG, PDF (with selectable text) and DOCX files in the scan's folders, locally. Groups show an average and a lowest pair score. *Compare* explains a pair with shared words and excerpts. Similar documents are **not** duplicates and cannot be deleted here; byte-identical files are excluded and counted on the Duplicates page. Skipped documents are listed with the reason.
4. **Analytics**: storage by file type, duplicate storage, trends and scan speed, from stored scan results. Scans made before per-type statistics were added have no per-type data and say so.
5. **History**: past scans, their duration, status and errors. **Settings**: theme, default scan options, excluded folders, clearing history (removes records only, never files).

## Reading similarity scores
A score is the cosine similarity of word and word-pair weights (TF-IDF), shown as a percentage. 90%+ usually means near-copies or light edits. It does not understand meaning: a paraphrase can score low and a template with different details can score high. Always open both documents before acting.

## Limits
Scanned PDFs (images) and password-protected files are skipped. At most 5,000 documents per similarity run; choose fewer folders if you hit the limit.

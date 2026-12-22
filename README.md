# Reference Builder

**Windows · Python 3.11+ · SQLite · v1.6.5**  
[日本語の説明](#日本語)

Write citations directly in Word and keep one portable reference database per manuscript. Reference Builder reads a .docx file, retrieves metadata for PMIDs and DOIs, and saves the results in SQLite. The desktop interface is in Japanese.

## Write in Word

| Example | Meaning |
| --- | --- |
| `[[11479568_PURE]]` | PMID with an optional note |
| `[[10.1038/90802]]` | DOI |
| `[[4912319_Nomura, 7038683_Nierhaus]]` | Multiple papers at one location |
| `[[Smith et al., 2026]]` | Placeholder for manual review |

## Get started

1. Download this repository with **Code → Download ZIP** and extract it. Install [Python for Windows](https://www.python.org/downloads/windows/) with Tcl/Tk and SQLite. No pip packages are required.
2. Double-click **Start.cmd**. Choose **Word から新規作成** and select the manuscript.
3. Enter a contact email for new PMID lookups and click **文献を取得**. Review the results and save with **SQLite を保存**.
4. To browse offline, choose **DB を開く** and **文献一覧を見る**. To update, open the database, choose **改訂 Word を選択**, select the revised manuscript and fetch again. Use **Ctrl+Shift+S** to save a separate copy.

The app reads body text and tables, excluding footnotes, endnotes and comments. It leaves the Word file unchanged. Edit citations in the original manuscript.

## Optional formatting with ChatGPT

Attach the original Word file, matching SQLite file and [Japanese prompt](ReferenceBuilder-Prompt-JA.txt) to a chat that supports file analysis. Specify the target journal. Check the resulting document for citation order, placeholders and scientific typography.

## Data handling

The desktop app processes the manuscript locally. PMID queries send IDs and a contact email to NCBI. DOI queries send identifiers to Crossref or DataCite. The browser preview creates a temporary HTML file. Keep manuscripts, databases, backups and previews private. Only upload documents to external services if permitted.

## 日本語

Word 原稿に上の表のように引用を書き、原稿ごとに文献情報を SQLite ファイルに保存する Windows アプリです。画面は日本語です。

1. **Code → Download ZIP** からダウンロードし、すべて展開します。Python 3.11 以降の通常版（Tcl/Tk・SQLite 付き）が必要です。
2. **Start.cmd** をダブルクリックし、**Word から新規作成** で原稿を選びます。
3. 新しい PMID があれば連絡先メールを入力し、**文献を取得** → **SQLite を保存** と進みます。
4. **DB を開く** からオフラインで文献を閲覧できます。改訂時は **改訂 Word を選択** から再取得し、上書きか別名保存を選べます。

対象は本文と表です。脚注・文末脚注・コメントは含みません。引用の追加・修正は元の Word で行います。

投稿誌に合わせて整形したい場合は、元の Word、対応する SQLite、[依頼テンプレート](ReferenceBuilder-Prompt-JA.txt) を ChatGPT に添付し、投稿誌名を指定してください。変換後は引用の対応、仮置き、学名の斜体を確認してください。

原稿はアプリ内で処理します。PMID と連絡先は NCBI に、DOI は Crossref または DataCite に送信します。原稿、DB、バックアップ、一時 HTML は公開せず、外部サービスへの添付前に共有可否を確認してください。

[詳しい操作方法・バックアップと復元](README.txt)

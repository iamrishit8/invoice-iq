# Labels

Correct values for the tuning and test invoices. The invoice files are not stored here:
`uv run python -m evals.fetch_data` (from `backend/`) downloads them.

Both sources are licensed [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/):

- [Divya52/indian-gst-invoices](https://huggingface.co/datasets/Divya52/indian-gst-invoices): made-up
  invoices. The `scan` and `pdf` labels are converted from its values to our fields.
- [rajdeepsingh67/indian-pharmacy-invoices](https://huggingface.co/datasets/rajdeepsingh67/indian-pharmacy-invoices),
  built on the "Medical Bills Dataset" by dhruvasingh and the Roboflow project "docparse": real
  invoices. The `real` labels were written for this project from the images.

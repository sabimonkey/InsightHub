# Third-party license notes

InsightHub's own source is distributed under Apache-2.0 (see `LICENSE`). Dependencies remain under their respective licenses; the project license does not relicense them.

## Backend

The Python 3.11 release lock was inspected from installed package metadata. It includes permissive licenses (MIT, BSD, Apache-2.0, ISC, PSF, MPL and others), as well as dependencies that need separate attention:

- **Crawl4AI 0.9.5**: pinned as the sole generic browser acquisition engine and licensed under Apache-2.0 according to its wheel metadata. Its required dependency tree also installs packages such as Patchright, `playwright-stealth`, and `unclecode-litellm`; InsightHub explicitly disables Crawl4AI stealth and does not call its LLM features. These remain third-party distributions with their own license and notice obligations, so a final redistributed image should retain their notices and have a generated SBOM reviewed.

- **PyMuPDF 1.28.2**: the release lock pins this version. The application imports `fitz` in `backend/app/services/extraction/pdf_extractor.py` and `backend/app/services/synthesis/exporting.py`; the Docker build installs the pinned wheel into its Backend and Worker images. Upstream documentation says PyMuPDF/MuPDF are available under GNU AGPL or a commercial license from Artifex. The public source snapshot itself contains no PyMuPDF wheel or built image, but users building and redistributing the supplied container image would include it. Because the application imports the library in-process, whether the combined application can be conveyed under the current Apache-2.0 project license, and what corresponding-source/notice obligations apply to a hosted or redistributed deployment, requires a rights-holder or qualified legal review. This report does not determine derivative-work status or assert legal compliance. See [PyMuPDF license information](https://pymupdf.readthedocs.io/en/latest/about.html#license-and-copyright), [Artifex licensing](https://artifex.com/licensing), and [GNU AGPL section 13](https://www.gnu.org/licenses/agpl-3.0.html#section13).
- Two installed Python distributions did not declare a license in their package metadata (`colorama`, `setuptools`); their upstream license files should be used for a formal software bill of materials.

## Frontend

The installed npm dependency tree contained license metadata for all 158 discovered packages. The metadata includes MIT, Apache-2.0, BSD, MPL, ISC, BlueOak and CC0 licenses. This is an inventory of metadata, not a replacement for retaining each package's license and notice files in redistributed bundles.

## Release review

This note is not legal advice. The owner chose to keep PyMuPDF pending review; no dependency was replaced and no license was changed. Before publishing a distributable container or operating a hosted deployment, the owner must decide whether to obtain an Artifex commercial license or follow an AGPL-compliant distribution/remote-source path, and confirm whether the combined application's Apache-2.0 licensing is compatible with the chosen path. The official materials establish the dual-license options and AGPL's network-source provision for modified versions, but do not by themselves resolve how the project's complete integration should be licensed.

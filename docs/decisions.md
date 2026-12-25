# Decisions log

Each entry: the choice, the alternatives, and why. Newest first.

## D-024: Customers see a word, never a number

- **Choice:** a shop can open a page that shows each counted product as "Available", "Few left" or "Ask the shop". The label is taken from the low end of the stock range: available from 5 pieces, few from 1, otherwise ask. Counts older than 10 days, and products never counted, are always "Ask the shop"; the page never says "out of stock". The page is closed until the shopkeeper opens it, its link has 72 random bits, any product can be hidden, and a new link can replace the old one. The QR code is drawn in the browser, so the link is not sent to another service.
- **Alternatives:** exact numbers; "in stock / out of stock"; a page that is on by default; a link with the shop's name or number in it.
- **Why:** stock is an estimate, and a wrong number costs a customer a trip. Exact stock also tells competitors how fast things sell. Using the low end means the page errs towards "ask" instead of promising something that may be gone.
- **What the public route gives out:** the shop's name, an optional WhatsApp number, how many days ago stock was last counted, and product names with labels. A test checks that no quantity, distributor or id is in it.
- **Limits:** the rest of the API has no login yet, so the page must not be put on the internet before that is added.

## D-023: A new shop starts with a product list, and its own products win close calls

- **Choice:** a new shop can load 519 common Indian products with one tap, built from Open Food Facts and Open Beauty Facts by strict rules and then read through by hand. With a list this long, label matching changed in three ways: the most specific name whose words are on the pack wins ("Vita Marie Gold" over "Marie Gold"); a product the shop already has wins a close call; and a doubt about size only is never settled by a guess, but shown as "is it one of these?".
- **Alternatives:** start empty; ship the 27,000 Indian records unfiltered; load the long list and keep the old matching.
- **Why:** an empty list means typing every product. The raw records are too messy: sizes inside names, owners written as brands, spelling mistakes, even barcodes as names. Of 2,399 records fetched, 519 were kept.
- **Measured on 62 product photos:** with 32 products in the list, label reading named 26 and offered the right one in 12 more. With 528 products and the old matching it named only 6 correctly and 1 wrongly. With the new matching a shop that has these products gets 12 named and 26 offered; a brand-new shop gets 8 named and 30 offered; none named wrongly. So both reach 38 of 62, as with the short list, but more often as a question.
- **Effect:** in the app with the real models, the first photo of a new shop (a composite of 8 packs, nothing taught) gave a name or a short choice for all 8. One was the wrong size, because the right one is not in the list.
- **CSV import:** columns are found by common headings, rows of one product (medicine batches) are joined and their stock added up, and nothing is saved until the shopkeeper has seen a preview.
- **Limits:** the 62 photos mostly show products that helped choose the list, so a shop with unusual products will get fewer suggestions. Real exports from billing programs have not been tried.

## D-022: Taps earn trust from matching packets, not from a counter

- **Choice:** a tapped reference becomes trusted when at least three packets given the same name look alike (CLIP similarity 0.75 or more) and come from at least two shelf photos. It is held back if it is closer to a trusted reference of another product, and ignored if it scores below 0.60 against every other reference of its product. The status is worked out again from all of a product's references whenever one is added or removed. A reference on probation no longer hides a trusted one of the same product that also matches.
- **Alternatives:** count every tap; trust the first tap; leave taps on probation and rely on barcodes.
- **Why:** the plan was to trust a tapped product after two or three confirmations, but each confirmation created a separate reference with its own count of one, so nothing was ever promoted: a product confirmed eight times by tap was still a question. A plain counter would promote mistakes, because one wrong answer is easily tapped along a whole shelf. Working the status out from the references also means undo (D-021) takes back trust without extra bookkeeping.
- **Thresholds:** on 30 products with two real photos each, the two photos scored 0.63 to 0.95. At 0.75, 67% of those pairs count as alike, against 3.6% of the pairs of different products. At 0.60 none of the same-product pairs would be ignored.
- **Effect:** in a trial with the real model on composite shelves, five products taught only by taps were unknown on day 1, questions on days 2 and 3, and green and correct on days 4 and 5. Four Parle-G packets tapped as Tata Salt on one shelf stayed a question on the next one. The packs were altered copies of one photo each, so real shelves may take longer.
- **Limits:** picture similarity cannot separate sizes that share a design (two Sprite sizes score 0.92). Green still needs a second signal for that. The same mistake repeated on several shelves would earn trust until it is undone. References made earlier are only re-evaluated when their product is next answered or undone.

## D-021: Undo removes the lesson, not only the answer

- **Choice:** each reference remembers the packet it was cut from. Undoing an answer deletes the references and pictures that packet taught, then recognises every packet still waiting for an answer again. Changing an answer replaces its lesson. Saving a count again replaces the earlier count from the same photo. Undo works per packet, or for all packets given the same product at once.
- **Alternatives:** clear only the answer; mark the reference as quarantined and keep it; undo just the last action.
- **Why:** the harm in a wrong answer is what it teaches. In the trial behind D-020, one wrong barcode turned two neighbours green, and "Confirm all" would then teach the mistake twice more. Clearing the answer alone would leave all three wrong references in use. A quarantined picture has no later use here, so it is deleted.
- **Effect:** the same mistake was replayed in the app with the real models: three Parle-G packets saved as Sprite and counted. "Undo all 3" returned them to "not taught yet", removed the three pictures, and saving again removed Sprite from the stock.
- **Also fixed:** a re-check now uses every box on the shelf, not only the waiting ones, so an answered packet keeps its own label words where boxes overlap.
- **Limits:** references made before migration 0003 have no link to their packet and cannot be found by undo.

## D-020: Teach from the review screen, and ask before trusting a barcode

- **Choice:** any packet the app cannot name can be answered on the spot: photograph the barcode, search by name, or add a new product. The packet's crop from the shelf photo becomes the reference, so no second photo is needed. Barcode photos are read on the server with OpenCV. A barcode match shows the product name and waits for one "Yes" before it is saved as a trusted reference. After each answer, only the packets that are still unknown are checked again, using the boxes already found.
- **Alternatives:** the browser's built-in `BarcodeDetector`; ZXing; saving a barcode match at once; a separate "add product" screen away from the shelf; a full new scan after teaching.
- **Why:** the browser's reader exists on some Android phones only. ZXing's Python package is blocked by Windows application control on the development laptop, as EasyOCR was. OpenCV misses bars that fill the picture, so the photo gets a margin first; with it, 95 of 96 drawn barcodes were read across eight conditions (close, far, tilted, upright, dim, slightly blurred), none wrongly, and heavily blurred ones were refused. The "Yes" was added after a trial run: the barcode of another product was saved for a Parle-G packet, trusted at once, and turned two more Parle-G packets into confident wrong answers.
- **Effect:** in a trial on a composite shelf of 8 real product photos with nothing taught, adding Parle-G once made the other two Parle-G packets green and correct. This is one run, not a benchmark.
- **Not done yet:** undoing a wrong answer, and a test on real barcodes and shelves.

## D-019: Read the label once per shelf with RapidOCR, and let clear words decide variants

- **Choice:** RapidOCR (PaddleOCR models on ONNX Runtime, Apache-2.0, CPU) reads the whole shelf photo once; each word goes to the smallest packet box around it. The words count as a signal only when they fit one catalogue product clearly: a printed barcode number with a valid check digit, or a name score of at least 80 that leads the runner-up by 5. When the words disagree with the picture, the packet becomes a question with the product named by the words offered first. OCR is off by default (`SHELFSENSE_OCR=rapid` turns it on).
- **Alternatives:** EasyOCR; reading every packet crop separately; no OCR.
- **Why:** on 62 product photos, an early version found the right product first on 64.5% with RapidOCR and 46.8% with EasyOCR. EasyOCR was faster (95 ms against 509 ms) but could not be re-measured with the final matcher, because Windows application control blocks one of its files on the development laptop. With the final matcher RapidOCR decides on 26 of 62 photos and is right on all 26; the rest stay undecided, mostly packs that show only a brand such as "Sprite". Reading 10 packets one by one took 6.2 s per shelf; reading the shelf once took 1.5 s, with 9 of 40 packets decided against 10, all correct, and the time does not grow with the number of packets.
- **Effect:** on composite shelves, packets named correctly rose from 61.7% to 66.7% and correct green answers from 14 to 20, with the one wrong green unchanged. Scans take 4.2 to 6.4 s instead of 2.6 to 3.0 s.
- **Not shown yet:** the Robin Starch / Robin Stysel mix-up that motivated this is covered by a unit test with simulated words, not by a repeat of the real shelf photo.

## D-018: Say "not taught yet" instead of guessing

- **Choice:** a packet that only has a middling picture match (no exact-print match, no label text, picture below the "high" threshold) is red, "not taught yet", with the best guess kept as a one-tap "Is it ...?". If the print clearly matches a taught product but no size or variant wins (Maggi 70 g and 140 g share one design), it stays yellow. Red packets are never counted until the shopkeeper says what they are.
- **Alternatives:** keep every middling match as a yellow "pick one" question (the old rule); raise the picture threshold so fewer guesses pass.
- **Why:** on two real shelf photos found online, one packet per brand was taught and the rest of the shelf recognised. Under the old rule every untaught product (Valvo, Carbolic, Natro and so on) got a confident-looking wrong suggestion, which in a new shop would be most of the shelf. With this rule, 27 boxes on the first photo went from a wrong guess to red, none of them a taught product, and 4 untaught boxes still get a wrong guess. A plain threshold could not do this: picture similarities of untaught products (0.69 to 0.87) overlap those of correct matches. On composite shelves, where every product is taught, packets named correctly fell from 75.0% to 61.7%, but the right product is still named or offered first for 75.0%; the difference is that 8 of them now say so honestly and are not counted as a guess.

## D-017: The phone app looks like a shop signboard

- **Choice:** direction B, "Signboard": signboard yellow (#FFCC00), black and white, Anek Devanagari in condensed weights, big numbers. Neo-brutalism (thick borders, hard offset shadows) for actions, flat colour underneath, minimal rows for long lists. Glass only over the live camera, a carbon-copy order slip only on Orders, soft clay shapes only on empty screens. No neumorphism.
- **Alternatives:** "Notebook" (ruled copy, ball-pen ink, handwriting), "Steel shelf" (quiet grey, photo-first). Seven named styles were judged on the same button and chip.
- **Why:** the app is used in bright shops and sunlight, one-handed, on cheap phones. Thick borders and hard shadows keep every button obviously tappable in glare; the look comes from kirana signboards, so it does not read as a template. Neumorphism failed the contrast check (about 2.1:1 against a 4.5:1 minimum). Recognition levels differ by shape and wording as well as colour.

## D-016: A calibrated stock range, and reorder by lead time

- **Choice:** the stock range uses three sources of uncertainty: the sales rate (EWMA variance), day-to-day randomness of sales (Poisson: variance = rate x days) and counting error (20% of the count), at 1.28 standard deviations (an 80% interval). Order when days left <= lead time + safety days; quantity covers lead + safety + 7 days, rounded up to whole packs. Old counts or rates guessed from deliveries give "check" instead of "order".
- **Alternatives:** a range from rate uncertainty only; reorder at a fixed stock level.
- **Why:** measured on simulated shops, the first range contained the true stock only 29% of the time; adding sales randomness and counting error raised it to 82%. The planner reached 1.0% stockout days against 12.8% for reordering when empty and 4.5% for fixed weekly orders (which held 2.7x more stock). In a smaller run fixed weekly orders had slightly fewer stockouts by overstocking, so the claim is "similar service with far less stock", not "fewest stockouts". Parameters are tuned on simulation and must be re-checked with real shops.

## D-015: SQLite locally, PostgreSQL proven in CI; per-shop index in memory

- **Choice:** SQLAlchemy models and Alembic migrations that run on both SQLite and PostgreSQL. Local development uses SQLite; CI runs the API and migration tests against a PostgreSQL (pgvector) service. Embeddings are stored as float32 bytes with model name and dimension; each shop's reference index is rebuilt in memory from the database and invalidated on change.
- **Alternatives:** PostgreSQL only; pgvector search from the start.
- **Why:** the development laptop has no Docker yet, and SQLite keeps setup to one command. One shop has a few hundred references, so exact in-memory search takes milliseconds; pgvector becomes worth it for the shared library across shops. Storing the model name stops references from different models being mixed in one search. The table is named `product_references` because `references` is a reserved SQL word.

## D-014: Nested boxes are resolved by confidence, and composites are scored packet-in-tile

- **Choice:** a box inside a higher-scoring box is a part and is dropped; a box holding two or more boxes that score as high is a row and is dropped. Composites are scored by "packet inside its photo tile", with strict IoU reported alongside.
- **Alternatives:** drop any box that contains two others; score with IoU 0.5 only.
- **Why:** measured on 60 packets, the old rule deleted whole packets (Maggi, Lay's, KitKat) and kept their logos: strict recall 68.3%, precision 51.9%. The new rule reached 78.3% / 72.3% strict and 100% / 92.3% packet-in-tile. Strict IoU alone under-reports because each true box is a whole photo tile while the detector correctly boxes only the packet inside it.

## D-013: Open-vocabulary detection (OWLv2) instead of training YOLO; MIT licence

- **Choice:** OWLv2 (Apache-2.0) with text prompts ("a product packet", "a plastic bottle", "a jar", ...), no training. The repository is MIT licensed.
- **Alternatives:** Ultralytics YOLO trained on SKU-110K; train a detector on our own labelled shelves.
- **Why:** Ultralytics YOLO is AGPL-3.0, which would make the whole repository AGPL, and has no ready shelf weights: training needs a 13 GB dataset and many hours on a 4 GB GPU. OWLv2 works today and stays behind the `Detector` interface, so a small fast detector can later be trained on its outputs (knowledge distillation) if 3.7 s per photo is too slow.

## D-012: CLIP with SIFT re-ranking is the default recognition path

- **Choice:** CLIP ViT-B/32 embeddings for retrieval, then SIFT keypoint re-ranking of the top candidates.
- **Alternatives:** classical baseline (best on synthetic data), fusion, ORB re-ranking.
- **Why:** on 32 real Indian products (Open Food Facts photos, 36 queries), CLIP + SIFT reached 80.6% top-1 against 52.8% for the baseline with ORB. The synthetic benchmark had ranked them the other way round, which is the reason D-011 waited for real photos. Fusion did not help on real photos. The set is small, so this is revisited when the test set grows.

## D-011: Keep baseline, CLIP and fusion; choose the embedder on real photos

- **Choice:** ship all three behind the `Embedder` interface and decide with `shelfsense evaluate` on real product images.
- **Alternatives:** adopt CLIP because it is the stronger model in general.
- **Why:** on the synthetic benchmark CLIP scored 21.3% top-1 against 61.3% for the baseline, and found the right brand only 29% of the time. Flat generated cards lack the photographic detail CLIP was trained on, so the synthetic set says more about the data than the model. Fusion was best (66.7%; 86.0% with keypoints). The choice waits for real data instead of a guess.
- **Also fixed:** OpenAI CLIP weights need the QuickGELU activation (`ViT-B-32-quickgelu`); the plain config loads silently with mismatched activations.

## D-010: A classical embedding baseline first, behind an interface

- **Choice:** an `Embedder` interface with a colour-histogram + edge-layout baseline; CLIP plugs in later as an optional extra.
- **Alternatives:** start with CLIP directly.
- **Why:** CI stays fast with no multi-gigabyte model download, and the learned model gets a baseline to be measured against instead of an unmeasured claim.

## D-009: Variants are decided by comparing candidates, not by a fixed keypoint threshold

- **Choice:** `best_match` accepts a variant only if its inlier count beats the runner-up by at least 1.3x.
- **Alternatives:** accept any candidate above a fixed inlier count.
- **Why:** measured on generated packets, the wrong size of the same brand still collected 46 inliers against 68 for the right one, because brand text and logo are shared. A fixed threshold would accept both; the ratio separates them.

## D-008: Product images come from the internet, kept out of the repository

- **Choice:** collect product images from public web sources (Open Food Facts first), record each image's source URL, store them outside git.
- **Alternatives:** photograph products in shops; commit images to the repo.
- **Why:** much faster to build a catalogue. Images belong to their owners, so the repo publishes code only. Augmentation (lighting, blur, glare, perspective) narrows the gap between studio images and shelf photos.

## D-007: Promise "never run out", not exact stock

- **Choice:** estimate stock from real counts plus a learned sales rate; exact stock only for shops that already record sales.
- **Alternatives:** require every sale to be recorded.
- **Why:** most small shops never bill, so exact stock would need a habit they do not have.

## D-006: Barcode-anchored teaching

- **Choice:** a new packed product is identified once by its barcode; after that, photos are matched only against the shop's own products.
- **Alternatives:** identify every product from the front of the pack against all products in India.
- **Why:** turns open-world recognition into a closed set of a few hundred items, which is far more accurate, and every reference starts verified.

## D-005: Green needs two independent signals

- **Choice:** auto-accept only when two of picture, keypoints, label text and barcode agree.
- **Alternatives:** accept on a high image-similarity score.
- **Why:** a wrong automatic match would be saved as a reference and repeat forever.

## D-004: Retrieval instead of retraining

- **Choice:** store embeddings of confirmed crops in a vector index and match by nearest neighbour.
- **Alternatives:** train a classifier and retrain for every new product.
- **Why:** a new product is learned from one photo instantly, with no training run.

## D-003: Free, open-source models only

- **Choice:** YOLO, CLIP, OpenCV, PaddleOCR and a small vision-language model (Florence-2) on our own hardware.
- **Alternatives:** paid vision APIs.
- **Why:** no per-photo cost for low-margin shops. The development GPU has 4 GB, which rules out 7B vision-language models.

## D-002: Phone web app (PWA) plus Python backend

- **Choice:** camera and review screen in the browser; heavy AI on the server.
- **Alternatives:** native Android app.
- **Why:** one codebase, nothing to install, and cheap phones stay fast. Native can come later for offline recognition.

## D-001: Shop levels

- **Choice:** the same stock record fed by different inputs depending on what a shop already has (notebook, UPI, barcode scanner, billing software).
- **Alternatives:** one input method for every shop.
- **Why:** meets each shop where it is and works alongside existing billing software instead of replacing it.

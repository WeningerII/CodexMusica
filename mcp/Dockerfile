# Build once in CI, qualify this image ID, and promote its registry digest.
# Official node:22.23.4-bookworm-slim manifest (Node security release 2026-10-21), verified 2026-10-23.
FROM node:22.23.4-bookworm-slim@sha256:de170b39439eb0e5a3444ad7d60b015614a381e10fecae2e30ec9e735122f38d AS runtime-base
# Take every Debian fix published since the base digest was cut (the
# 2026-10-23 scan of the built image found tzdata DLA-4854-1 behind); the
# image is qualified by its own ID, so this adds no unqualified bytes.
RUN apt-get update \
 && apt-get upgrade -y --no-install-recommends \
 && apt-get install -y --no-install-recommends python3 python3-pip \
 && rm -rf /var/lib/apt/lists/*
WORKDIR /app/mcp
COPY mcp/package.json mcp/package-lock.json ./
RUN npm ci --omit=dev
COPY mcp/requirements-runtime.txt ./
RUN python3 -m pip install --no-cache-dir --break-system-packages \
    --only-binary=:all: --require-hashes -r requirements-runtime.txt

# The approved Library Site keeps this snapshot identity in every request.
# Retain only its admitted catalog from the exact already-qualified image;
# advancing the connector must not remove the Site's immutable source bytes.
FROM ghcr.io/weningerii/codexmusica/lyrics@sha256:3a9ad3711a338653cb1dc97e81badae2ab9a330eb624ae154e0c8b33e805e7f7 AS approved-library

FROM runtime-base AS harness-source
WORKDIR /source
COPY lyric-harness ./lyric-harness
RUN cd lyric-harness \
 && python3 -c "import lyric_harness; lyric_harness.fetch_data()" \
 && python3 quality/fetch_data.py --runtime

# Compute the receipt on the same interpreter and assembled, approved grader
# inputs while the independent Library catalog and stores are built. The final
# stage below admits this receipt against the actual assembled runtime, or
# computes all witnesses there if admission fails.
FROM harness-source AS capacity-proof
# The requirements file gives COPY a source even when no seed was restored.
COPY mcp/requirements-runtime.txt mcp/capacity_verification.json* /app/mcp/
RUN cd /source/lyric-harness \
 && python3 quality/release_assets.py --assemble /proof/runtime \
 && cd /proof/runtime \
 && timeout --signal=TERM --kill-after=15s 45m python3 quality/verify_capacity.py \
      --output /app/mcp/capacity_verification.json --workers=4 --reuse-valid

FROM harness-source AS catalog
RUN cd lyric-harness \
 && python3 -m library.registry > library/methods.json \
 && python3 -c "from pathlib import Path; from library.contracts import RESULT_SCHEMA, canonical_json; Path('library/schema.json').write_text(canonical_json(RESULT_SCHEMA) + '\\n', encoding='utf-8')" \
 && python3 -m library.catalog build --output /build/library-canonical \
      --repo-sha feca512a6cb3de76e2751ba7d475d50ea594e044 \
      --source-manifest library/catalog_sources.json

FROM catalog AS assets
COPY --from=approved-library /app/lyric-harness/library/snapshot /build/library-approved-5226
RUN cd lyric-harness \
 && python3 quality/release_assets.py --assemble /runtime/lyric-harness \
      --reader-catalog /build/library-canonical \
      --retain-reader-catalog /build/library-approved-5226 \
        5226b4fbe427848759a626560b18b361990ef8c80debece031d770e363febc9e \
        ghcr.io/weningerii/codexmusica/lyrics@sha256:3a9ad3711a338653cb1dc97e81badae2ab9a330eb624ae154e0c8b33e805e7f7 \
 && python3 quality/release_assets.py --root /runtime/lyric-harness \
      --staged-data /runtime/lyric-harness/data --check

# The Library browser API's read-only stores (docs/library-native-design.md),
# all from the canonical catalog this image's reader serves: the exact-search
# store (/library/v1/search, /metadata), the selection-export store and the
# whole-corpus packages. The corpus and approved runtime assets can build
# alongside the site export. Search and selection export share that export
# and build independently. verify_downloads checks the parts before deletion;
# the server re-hashes each package before it serves one.
#
# The exporter finds the label registry at <source>/../../data and the
# engine references at <source>/.., and silently attaches nothing when they
# are absent, so it reads the catalog through library/snapshot (a link to
# the built catalog), and the attachment is asserted as library-site.yml
# asserts it.
FROM catalog AS library-site-export
RUN cd /source/lyric-harness \
 && ln -s /build/library-canonical library/snapshot \
 && python3 -m library.catalog_site_export \
      --source library/snapshot --output /build/library-site-export \
 && python3 -c "import hashlib, json; m = json.load(open('/build/library-site-export/import_manifest.json')); want = hashlib.sha256(open('data/lyric_label_prefixes.json', 'rb').read()).hexdigest(); assert m['derived_metadata']['label_registry_sha256'] == want, 'label registry not attached'; assert {'methods', 'result_schema', 'label_prefixes', 'source_records'} <= set(m['references']), 'references not attached'"

FROM library-site-export AS library-search
RUN cd /source/lyric-harness \
 && python3 -m library.search_store /build/library-site-export /library/search

FROM library-site-export AS library-exports
COPY mcp/library_exports.js /source/mcp/
RUN node /source/mcp/library_exports.js build /build/library-site-export /library/exports

FROM catalog AS library-corpus
RUN cd /source/lyric-harness \
 && python3 -m library.catalog_downloads /build/library-canonical /library/corpus \
 && python3 -m library.catalog_downloads /build/library-canonical /library/corpus --verify-existing \
 && rm -f /library/corpus/*.part-*

FROM runtime-base AS production
# npm ran once, above, to install dependencies; the server, every CI gate and
# every qualification run start `node` or `python3`, never npm or npx. Removed
# from the final image because npm's own bundled packages were the only
# fixable findings left in the base (Trivy 0.76.1, 2026-10-23: brace-expansion,
# ip-address, pacote, picomatch, sigstore, under /usr/local/lib/node_modules/npm).
RUN rm -rf /usr/local/lib/node_modules/npm /usr/local/bin/npm /usr/local/bin/npx
WORKDIR /app
COPY src/song-forms.mjs src/song-form-mandate.mjs src/song-form-creation.mjs src/song-form-grade.mjs src/song-form-line-requirements.mjs src/song-form-line-roles.mjs src/song-form-printing.mjs src/song-form-divisions.mjs src/song-form-function-readings.mjs src/song-form-section-arrangement.mjs src/song-form-section-melody.mjs src/song-form-imitative-score.mjs src/song-form-closing-chord.mjs src/song-form-ensemble.mjs src/song-form-spoken-close.mjs ./src/
COPY data/song-forms.json ./data/
COPY scripts ./scripts
COPY references ./references
COPY mcp/*.js mcp/production-config.json ./mcp/
COPY --from=capacity-proof /app/mcp/capacity_verification.json ./mcp/
# The Library search fold table (mcp/library_search.js imports it).
COPY mcp/library_casefold.json ./mcp/
COPY mcp/qualify_reader.mjs ./mcp/
COPY mcp/reader_store_inflate.mjs ./mcp/
COPY mcp/worker.py mcp/gemini_proposer.py ./mcp/
# Only approved runtime assets reach a final layer; research corpora and optional
# uncleared norms remain outside the deployed image.
COPY --from=assets /runtime/lyric-harness ./lyric-harness
# The Library stores (built above); without them the routes answer 503.
COPY --from=library-search /library/search ./library-data/search
COPY --from=library-exports /library/exports ./library-data/exports
COPY --from=library-corpus /library/corpus ./library-data/corpus
ARG RENDER_GIT_COMMIT=""
ARG BUILD_RELEASE_ID=""
RUN node -e 'const fs=require("fs"); const commit=process.env.RENDER_GIT_COMMIT, release_id=process.env.BUILD_RELEASE_ID; if(!/^[a-f0-9]{40}$/.test(commit||"") || !/^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$/.test(release_id||"")) throw new Error("A full commit and unique CI release ID are required"); fs.writeFileSync("/app/mcp/build_identity.json",JSON.stringify({version:1,commit,release_id})+"\n",{mode:0o444});'
# Admit the early receipt against the final assembled source and data tree.
# A receipt the final runtime refuses still requires every reviewed witness
# to be measured here within the existing bound.
#
# --workers=4 SINCE 2026-09-09, AND THIS LAYER IS WHY IT MATTERS MOST.
# MEASURED from CI run 34358366237's BuildKit step timings: this RUN was
# 938.7s of a 968s build -- 97.0% of it. Every other layer combined is under
# 30s (apt 10.3s, npm ci 1.5s, pip 2.3s, the asset assembly 2.1s), so this
# build was never a caching problem ~~and a build cache would have bought
# nothing worth having~~. It was one serial pool.
#
# AND AT FOUR WORKERS IT WAS STILL 95% OF THE BUILD, ON EVERY RUN SINCE.
# MEASURED 2026-09-10: 619.5s of a 647s build (run 34466733505) and 418.3s of
# 450s (run 34436957228). The struck sentence was true of a LAYER cache --
# this RUN sits below two per-run ARGs, so BuildKit could never have reused
# it -- and wrong about what a cache is for. The receipt is a pure function of
# what `certification_identity` reads (source ASTs, lexical data, judge
# tables, declarations, the exact interpreter build) plus the table bytes,
# and no field of it is a timing, so a receipt that passes the admission the
# server runs at boot IS the receipt this run would have written. So since
# 2026-09-10 (M-267) the layer admits before it measures: CI seeds the path
# with the newest receipt it has banked (see the COPY above), and
# `--reuse-valid` keeps it if and only if `require_current_proof` -- the
# boot-time check, unchanged -- accepts it for THIS interpreter, THIS source
# tree and THIS table. Anything else, including no seed at all, measures
# exactly as before. A seed from another Python build is refused by the same
# line that refuses it at boot, which is the sentence at the top of this
# comment. WHAT THE ADMISSION DOES NOT LOOK AT is the layers under this one
# -- the base image, the pinned wheels, the staged assets other than the two
# lexical files -- and that is guarded by WHERE CI takes the seed from: its
# cache prefix hashes this Dockerfile, requirements-runtime.txt and
# data/runtime_assets.json, so a seed is only ever restored from a build of
# the same layers. A seed supplied by hand to a local build has no such
# guard: take it only from an image built from the same three files.
#
# The 81 witnesses are independent, `pool.map` preserves the order they were
# sorted into, and no witness record carries a timing -- so the receipt this
# layer bakes in is the same receipt either way. Verified directly rather than
# argued: the first 16 certified witnesses produce byte-identical records
# serially and at 4 workers, and a full 81/81 run at --workers=4 completed in
# 9m58s wall against 25m57s of CPU. The 45m bound stays: it bounded the serial
# cost and it bounds this one with more room, and a bound lowered on a single
# measurement is a flake waiting for a slow runner.
RUN cd /app/lyric-harness \
 && timeout --signal=TERM --kill-after=15s 45m python3 quality/verify_capacity.py \
      --output /app/mcp/capacity_verification.json --workers=4 --reuse-valid
ENV BUILD_GIT_COMMIT=$RENDER_GIT_COMMIT
ENV RENDER_GIT_COMMIT=$RENDER_GIT_COMMIT
ENV LYRIC_RELEASE_ASSETS_REQUIRED=1
ENV READER_CATALOG_DIR=/app/lyric-harness/library/snapshot
ENV LIBRARY_SEARCH_DIR=/app/library-data/search
ENV LIBRARY_EXPORT_DIR=/app/library-data/exports
ENV LIBRARY_CORPUS_DIR=/app/library-data/corpus
# Reader format (#656 Phase B): the deploy gate, scripts/reader_format_gate.mjs,
# refuses an image whose reader is older than the live store's
# reader-jobs-v1/store-format.json min_reader. "A" reads plain and gzip
# objects. Keep it equal to the last entry of READER_FORMATS in that script.
LABEL com.codexmusica.reader-format="A"
# Node heap cap. Without it Node 22 picks about 1,048 MiB in a 2 GiB box and
# the qualification's memory peak swings past its limit. 768 cut the peak by
# about 125 MiB with no slowdown. scripts/check_deploy_memory.js requires it.
ENV NODE_OPTIONS=--max-old-space-size=768
ENV PORT=8080
EXPOSE 8080
WORKDIR /app/mcp
CMD ["node", "server_http.js"]

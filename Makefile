# bis-opf-showcase — reproduce every number from a clean clone.
.PHONY: help install results figures page test secrets check status clean

PYTHON ?= python

# `make secrets` scans this branch's commits, SECRETS_BASE..HEAD, merge
# resolutions included (--diff-merges=remerge, git 2.36+). The base reaches the
# shell as an environment variable, never pasted into the command text. Only the
# command line changes it (`make secrets SECRETS_BASE=...`), not the environment.
GITLEAKS         ?= gitleaks
GITLEAKS_VERSION := 8.30.1
SECRETS_BASE     := origin/main
export GITLEAKS SECRETS_BASE
# a config from the environment could allow everything
unexport GITLEAKS_CONFIG GITLEAKS_CONFIG_TOML

help:
	@echo "make install   install amplpy + open-source solver modules (highs, coin/ipopt)"
	@echo "make results   solve every case x model, verify, write results/*.json + summary.csv"
	@echo "make figures   render figures/*.svg from results/ with the brand palette"
	@echo "make page      assemble page/index.html from the template + figures + results"
	@echo "make test      pytest (loader, acceptance table, acpf cross-check, check tooling)"
	@echo "make secrets   gitleaks on origin/main..HEAD (SECRETS_BASE changes the base)"
	@echo "make check     test + secrets: the one verification command"
	@echo "make status    check, then publish the make-check status on HEAD (needs gh)"
	@echo ""
	@echo "case57 and case118 need a (free) AMPL Community Edition license:"
	@echo "  python -m amplpy.modules activate <uuid>   # from https://ampl.com/ce"

install:
	python -m pip install -r requirements.txt
	python -m amplpy.modules install highs coin

results:
	python scripts/run_all.py

figures:
	python scripts/figures.py

page:
	python scripts/build_page.py

test:
	"$(PYTHON)" -m pytest tests/ -q

# gitleaks exits 0 when its `git log` fails, so the same log is tried first and
# an error line from gitleaks fails the target. `true version` prints nothing.
secrets:
	@works() { "$$1" version 2>/dev/null | grep -Eq '^v?[0-9]+\.[0-9]+'; }; \
	g="$$GITLEAKS"; \
	works "$$g" || \
		g="$$(mise where aqua:gitleaks/gitleaks@$(GITLEAKS_VERSION) 2>/dev/null)/gitleaks"; \
	works "$$g" || { \
		echo "make secrets: gitleaks not found; install version $(GITLEAKS_VERSION) or set GITLEAKS=/path/to/gitleaks" >&2; \
		exit 1; }; \
	git rev-parse --verify --quiet "$$SECRETS_BASE^{commit}" >/dev/null || { \
		echo "make secrets: SECRETS_BASE is not a commit here; run git fetch or set it" >&2; \
		exit 1; }; \
	git log -p -U0 --diff-merges=remerge "$$SECRETS_BASE..HEAD" >/dev/null || { \
		echo "make secrets: git log failed; git 2.36 or newer is needed" >&2; \
		exit 1; }; \
	echo "gitleaks git --log-opts=--diff-merges=remerge $$SECRETS_BASE..HEAD --redact"; \
	out="$$("$$g" git --log-opts="--diff-merges=remerge $$SECRETS_BASE..HEAD" --redact --no-banner --no-color 2>&1)"; \
	rc=$$?; printf '%s\n' "$$out"; \
	if printf '%s\n' "$$out" | grep -q ' ERR '; then \
		echo "make secrets: gitleaks reported an error" >&2; exit 1; fi; \
	exit $$rc

check: test secrets

status:
	"$(PYTHON)" scripts/publish_status.py

clean:
	rm -f results/*.json results/*.csv figures/*.svg page/index.html
	find . -name __pycache__ -type d -exec rm -rf {} +

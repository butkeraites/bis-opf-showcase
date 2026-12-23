# bis-opf-showcase — reproduce every number from a clean clone.
.PHONY: help install results figures page test secrets check status clean

PYTHON ?= python

# `make secrets` scans this branch's commits, SECRETS_BASE..HEAD. It reaches the
# shell as an environment variable, never pasted into the command text.
GITLEAKS         ?= gitleaks
GITLEAKS_VERSION := 8.30.1
SECRETS_BASE ?= origin/main
export GITLEAKS SECRETS_BASE

help:
	@echo "make install   install amplpy + open-source solver modules (highs, coin/ipopt)"
	@echo "make results   solve every case x model, verify, write results/*.json + summary.csv"
	@echo "make figures   render figures/*.svg from results/ with the brand palette"
	@echo "make page      assemble page/index.html from the template + figures + results"
	@echo "make test      pytest (loader, acceptance table, acpf cross-check, status publisher)"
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
	$(PYTHON) -m pytest tests/ -q

# An unknown base fails here: gitleaks would scan nothing and pass.
secrets:
	@g="$$GITLEAKS"; \
	"$$g" version >/dev/null 2>&1 || \
		g="$$(mise where aqua:gitleaks/gitleaks@$(GITLEAKS_VERSION) 2>/dev/null)/gitleaks"; \
	"$$g" version >/dev/null 2>&1 || { \
		echo "make secrets: gitleaks not found; install version $(GITLEAKS_VERSION) or set GITLEAKS=/path/to/gitleaks" >&2; \
		exit 1; }; \
	git rev-parse --verify --quiet "$$SECRETS_BASE^{commit}" >/dev/null || { \
		echo "make secrets: SECRETS_BASE is not a commit here; run git fetch or set it" >&2; \
		exit 1; }; \
	echo "gitleaks git --log-opts=$$SECRETS_BASE..HEAD --redact"; \
	"$$g" git --log-opts="$$SECRETS_BASE..HEAD" --redact --no-banner

check: test secrets

status:
	$(PYTHON) scripts/publish_status.py

clean:
	rm -f results/*.json results/*.csv figures/*.svg page/index.html
	find . -name __pycache__ -type d -exec rm -rf {} +

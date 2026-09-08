# bis-opf-showcase — reproduce every number from a clean clone.
.PHONY: help install results figures page test lint clean

help:
	@echo "make install   install amplpy + open-source solver modules (highs, coin/ipopt)"
	@echo "make results   solve every case x model, verify, write results/*.json + summary.csv"
	@echo "make figures   render figures/*.svg from results/ with the brand palette"
	@echo "make page      assemble page/index.html from the template + figures + results"
	@echo "make test      pytest (loader, acceptance table, acpf cross-check)"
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
	python -m pytest tests/ -q

clean:
	rm -f results/*.json results/*.csv figures/*.svg page/index.html
	find . -name __pycache__ -type d -exec rm -rf {} +

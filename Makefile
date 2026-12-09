.PHONY: run check setup desktop clean

run:
	./raonix.sh

check:
	python3 -m py_compile raonix.py raonix_rtl.py
	@for script in raonix.sh scripts/*.sh; do bash -n "$$script" || exit 1; done
	@echo "checks passed"

setup:
	./scripts/setup.sh

desktop:
	./scripts/install-desktop.sh

clean:
	rm -rf __pycache__

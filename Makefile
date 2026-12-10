.PHONY: run check test setup desktop package-linux package-macos package-windows clean

run:
	./raonix.sh

check:
	python3 -m py_compile raonix.py raonix_rtl.py raonix_sessions.py raonix_agent.py raonix_markdown.py raonix_download.py
	@for script in raonix.sh scripts/*.sh packaging/*.sh; do bash -n "$$script" || exit 1; done
	@echo "checks passed"

test:
	python3 -m unittest discover -s tests -v

setup:
	./scripts/setup.sh

desktop:
	./scripts/install-desktop.sh

package-linux:
	./packaging/build-linux.sh

package-macos:
	./packaging/build-macos.sh

package-windows:
	powershell -ExecutionPolicy Bypass -File packaging/build-windows.ps1

clean:
	rm -rf __pycache__ tests/__pycache__ build dist

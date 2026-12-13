# refresh the package-local utilities when running from a checkout
.PHONY: bundle-utils
build tb-humble tb-jazzy shell-humble shell-jazzy: bundle-utils

bundle-utils:
	@export MODULE="$${PWD##*/}"; cd .. && python3 -m pkg.export --refresh-utils

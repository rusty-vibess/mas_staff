# user-facing TurtleBot setup commands
include make/hardware.mk
-include make/repo.mk
-include pkg/update/commands.mk

.DEFAULT_GOAL := help

COLOUR_RESET  := \033[0m
COLOUR_YELLOW := \033[33m
COLOUR_CYAN   := \033[36m
DISPLAY_GOALS := $(if $(MAKECMDGOALS),$(MAKECMDGOALS),help)

.PHONY: mast-head help bootstrap build export-image export check tb-humble tb-jazzy shell-humble shell-jazzy

ifndef PKG_INNER
mast-head:
ifneq ($(DISPLAY_GOALS),help)
	@printf "$(COLOUR_CYAN)==>$(COLOUR_RESET) TurtleBot setup\n"
	@printf "$(COLOUR_CYAN)==>$(COLOUR_RESET) Command: $(COLOUR_YELLOW)$(DISPLAY_GOALS)$(COLOUR_RESET)\n"
endif
endif

ifndef PKG_DISPATCH
##@ Main commands
help: mast-head ## Show available commands.
	@PYTHONPATH=$(if $(wildcard pkg),.,..) python3 make/help.py
	@printf "\nUsage: $(COLOUR_YELLOW)make <command>$(COLOUR_RESET)\n"
	@printf "Fresh baseline: make bootstrap BOOTSTRAP_ARGS=--not-pinned\n"
	@awk '\
		function row(name, text) { printf "  %-17s %s\n", name, text } \
		FNR == 1 { note = "" } \
		{ sub(/\r$$/, "") } \
		/^##@ / { printf "\n$(COLOUR_CYAN)%s$(COLOUR_RESET)\n", substr($$0, 5); note = ""; next } \
		/^## / { note = substr($$0, 4); next } \
		/^ *((override|export|private)[ \t]+)*[a-zA-Z0-9_.-]+[ \t]*(:|::|:::|[!?+])?=/ { \
			if (note != "") { \
				name = $$0; sub(/^ *((override|export|private)[ \t]+)*/, "", name); \
				sub(/[^a-zA-Z0-9_.-].*$$/, "", name); row(name, note) \
			} \
			note = ""; next \
		} \
		{ note = "" } \
		/^ *[a-zA-Z0-9_.-]+[ \t]*:[^#]* ## / { \
			match($$0, /[a-zA-Z0-9_.-]+/); name = substr($$0, RSTART, RLENGTH); \
			match($$0, / ## /); row(name, substr($$0, RSTART + RLENGTH)) \
		}' $(MAKEFILE_LIST)
	@printf "\n$(COLOUR_CYAN)==>$(COLOUR_RESET) Start here: $(COLOUR_YELLOW)make bootstrap$(COLOUR_RESET)\n"

bootstrap: mast-head ## Install Docker and flash OpenCR.
	@bash bootstrap/scripts/setup_opencr_docker.sh $(BOOTSTRAP_ARGS)

build: mast-head ## Prepare the Jazzy and Humble images.
	@bash bringup/scripts/build_image.sh tb-ros-jazzy
	@bash bringup/scripts/build_image.sh tb-ros-humble

export-image: mast-head ## Export a local image with DISTRO=jazzy or humble.
	@bash bringup/scripts/build_image.sh "tb-ros-$(DISTRO)" --export

export: mast-head ## Record this bootstrap version.
	@bash bootstrap/scripts/export_versions.sh

check: mast-head ## Check installed dependency versions.
	@bash bootstrap/scripts/check_versions.sh

##@ Robot bringup
tb-humble: mast-head ## Run the Humble robot drivers.
	@bash bringup/scripts/build_image.sh tb-ros-humble
	@$(COMPOSE_WITH_HARDWARE) run --rm --pull never --name turtlebot-tb tb-ros-humble

tb-jazzy: mast-head ## Run the Jazzy robot drivers.
	@bash bringup/scripts/build_image.sh tb-ros-jazzy
	@$(COMPOSE_WITH_HARDWARE) run --rm --pull never --name turtlebot-tb tb-ros-jazzy

shell-humble: mast-head ## Open a shell in the Humble robot container.
	@container=$$(docker ps -ql --filter status=running --filter label=com.docker.compose.project=turtlebot --filter label=com.docker.compose.service=tb-ros-humble) || exit; \
	if [ -n "$$container" ]; then \
		docker exec -it "$$container" bash; \
	else \
		bash bringup/scripts/build_image.sh tb-ros-humble && \
		$(COMPOSE_WITH_HARDWARE) run --rm --pull never tb-ros-humble bash; \
	fi

shell-jazzy: mast-head ## Open a shell in the Jazzy robot container.
	@container=$$(docker ps -ql --filter status=running --filter label=com.docker.compose.project=turtlebot --filter label=com.docker.compose.service=tb-ros-jazzy) || exit; \
	if [ -n "$$container" ]; then \
		docker exec -it "$$container" bash; \
	else \
		bash bringup/scripts/build_image.sh tb-ros-jazzy && \
		$(COMPOSE_WITH_HARDWARE) run --rm --pull never tb-ros-jazzy bash; \
	fi
endif

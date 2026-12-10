# user-facing TurtleBot setup commands
.DEFAULT_GOAL := help

COLOUR_RESET  := \033[0m
COLOUR_YELLOW := \033[33m
COLOUR_CYAN   := \033[36m
DISPLAY_GOALS := $(if $(MAKECMDGOALS),$(MAKECMDGOALS),help)

include make/hardware.mk

discovery-value = $(or $(strip $(call hardware-setting,$(1),$(2))),$(error Set $(1) when USE_DISCOVERY_SERVER=true))
discovery-address = $(call discovery-value,DISCOVERY_SERVER_HOST,$(1)):$(call discovery-value,DISCOVERY_SERVER_PORT,$(1))
humble-run = $(call hardware-compose,$(1)) run --rm --pull never \
	$(if $(filter true,$(call hardware-setting,USE_DISCOVERY_SERVER,$(1))),\
		-e 'ROS_DISCOVERY_SERVER=$(subst ','"'"',$(call discovery-address,$(1)))' \
		$(if $(filter true,$(call hardware-setting,ROS_SUPER_CLIENT,$(1))),-e ROS_SUPER_CLIENT=TRUE))

.PHONY: mast-head help bootstrap build export-image export check tb-humble tb-jazzy shell-humble shell-jazzy

mast-head:
	@printf "$(COLOUR_CYAN)==>$(COLOUR_RESET) TurtleBot setup\n"
	@printf "$(COLOUR_CYAN)==>$(COLOUR_RESET) Command: $(COLOUR_YELLOW)$(DISPLAY_GOALS)$(COLOUR_RESET)\n"

##@ Main commands
help: mast-head ## Show available commands.
	@printf "\nUsage: $(COLOUR_YELLOW)make <command>$(COLOUR_RESET)\n"
	@printf "Fresh baseline: make bootstrap BOOTSTRAP_ARGS=--not-pinned\n"
	@awk 'BEGIN { FS = ":.*## " } \
		/^##@ / { printf "\n%s\n", substr($$0, 5); next } \
		/^[a-zA-Z0-9_-]+:.*## / { printf "  %-20s %s\n", $$1, $$2 }' $(MAKEFILE_LIST)
	@printf "\n$(COLOUR_CYAN)==>$(COLOUR_RESET) Start here: $(COLOUR_YELLOW)make bootstrap$(COLOUR_RESET)\n"

bootstrap: mast-head ## Install Docker and flash OpenCR.
	@bash bootstrap/scripts/setup_opencr_docker.sh $(BOOTSTRAP_ARGS)

build: mast-head ## Prepare the Jazzy and Humble images.
	@bash bringup/scripts/build_image.sh tb-ros-jazzy
	@bash bringup/scripts/build_image.sh tb-ros-humble

export-image: mast-head ## Export a local image with DISTRO=jazzy or DISTRO=humble.
	@bash bringup/scripts/build_image.sh "tb-ros-$(DISTRO)" --export

export: mast-head ## Record this bootstrap version.
	@bash bootstrap/scripts/export_versions.sh

check: mast-head ## Check installed dependency versions.
	@bash bootstrap/scripts/check_versions.sh

##@ Robot bringup
tb-humble: mast-head ## Run the Humble robot drivers.
	@bash bringup/scripts/build_image.sh tb-ros-humble
	@$(call humble-run,$(compose-settings)) --name turtlebot-tb tb-ros-humble

tb-jazzy: mast-head ## Run the Jazzy robot drivers.
	@bash bringup/scripts/build_image.sh tb-ros-jazzy
	@$(COMPOSE_WITH_HARDWARE) run --rm --pull never --name turtlebot-tb tb-ros-jazzy

shell-humble: mast-head ## Open a shell in the Humble robot container.
	@container=$$(docker ps -ql --filter status=running --filter label=com.docker.compose.project=turtlebot --filter label=com.docker.compose.service=tb-ros-humble) || exit; \
	if [ -n "$$container" ]; then \
		docker exec -it "$$container" bash; \
	else \
		bash bringup/scripts/build_image.sh tb-ros-humble && \
		$(call humble-run,$(compose-settings)) tb-ros-humble bash; \
	fi

shell-jazzy: mast-head ## Open a shell in the Jazzy robot container.
	@container=$$(docker ps -ql --filter status=running --filter label=com.docker.compose.project=turtlebot --filter label=com.docker.compose.service=tb-ros-jazzy) || exit; \
	if [ -n "$$container" ]; then \
		docker exec -it "$$container" bash; \
	else \
		bash bringup/scripts/build_image.sh tb-ros-jazzy && \
		$(COMPOSE_WITH_HARDWARE) run --rm --pull never tb-ros-jazzy bash; \
	fi

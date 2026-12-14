export MODULE

.DEFAULT_GOAL := help

COLOUR_RESET  := \033[0m
COLOUR_YELLOW := \033[33m
COLOUR_CYAN   := \033[36m
DISPLAY_GOALS := $(if $(MAKECMDGOALS),$(MAKECMDGOALS),help)

.PHONY: mast-head help pkg

mast-head:
	@printf "$(COLOUR_CYAN)==>$(COLOUR_RESET) MAS Staff packages\n"
	@printf "$(COLOUR_CYAN)==>$(COLOUR_RESET) Command: $(COLOUR_YELLOW)$(DISPLAY_GOALS)$(COLOUR_RESET)\n"

##@ Package commands
help: mast-head ## Show available commands.
	@printf "\nUsage: $(COLOUR_YELLOW)make pkg MODULE=turtlebot3$(COLOUR_RESET)\n"
	@printf "Utility: $(COLOUR_YELLOW)make pkg MODULE=utils/RMW_zenoh$(COLOUR_RESET)\n"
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

pkg: mast-head ## Export a versioned package archive.
	@python3 -m pkg.export

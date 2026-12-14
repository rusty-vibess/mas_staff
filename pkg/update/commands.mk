# included only in exported packages
export MODULE
export DISPLAY_GOALS := $(or $(MAKECMDGOALS),help)
export MAKE

.PHONY: check-update update update-all rollback

##@ Package updates
check-update: mast-head ## Check for available releases.
	@python3 -m pkg.update $@

update: mast-head ## Choose an update or specify MODULE=<name>.
	@python3 -m pkg.update $@

update-all: mast-head ## Update the package and its utilities.
	@python3 -m pkg.update $@

rollback: mast-head ## Restore the last backup and disable automatic updates.
	@python3 -m pkg.update $@

ifneq ($(filter check-update update update-all rollback,$(DISPLAY_GOALS)),)
ifneq ($(words $(DISPLAY_GOALS)),1)
$(error Run package updates separately from other commands)
endif
else ifndef PKG_INNER
ifneq ($(filter-out help mast-head use-camera use-opencr,$(DISPLAY_GOALS)),)
# let a fresh make read the recipes after the updater has finished
PKG_DISPATCH := 1
.PHONY: pkg-dispatch $(DISPLAY_GOALS)
$(DISPLAY_GOALS): pkg-dispatch ;
pkg-dispatch: mast-head
	@python3 -m pkg.update run
endif
endif

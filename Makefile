.PHONY: release deploy bump

release:
	./infra/release.sh

deploy:
	./infra/release.sh --deploy

bump:
	uv version --bump patch --no-sync

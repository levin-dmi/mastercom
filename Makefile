.PHONY: release deploy

release:
	./infra/release.sh

deploy:
	./infra/release.sh --deploy

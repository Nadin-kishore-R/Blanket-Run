.PHONY: dev dev-backend dev-frontend test build deploy smoke destroy

PYTHON ?= python
AWS_REGION ?= ap-south-1

dev-backend:
	cd backend && USE_LOCAL_STORE=true $(PYTHON) -m uvicorn local_server:app --reload --port 8000

dev-frontend:
	cd frontend && npm run dev

dev:
	@echo "Run 'make dev-backend' and 'make dev-frontend' in separate terminals."

test:
	cd backend && $(PYTHON) -m pytest -v

build:
	cd frontend && npx tsc --noEmit && npm run build

deploy:
	bash scripts/deploy.sh

smoke:
	$(PYTHON) scripts/smoke_test.py

destroy:
	bash scripts/destroy.sh

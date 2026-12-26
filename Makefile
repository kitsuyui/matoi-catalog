.PHONY: test check-sources

test:
	python3 -B verify.py
	python3 -B -m unittest -v test_verify

check-sources:
	python3 -B verify.py --live

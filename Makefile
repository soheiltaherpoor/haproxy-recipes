.PHONY: test unit check

IMAGE ?= haproxy:2.8

# Everything. Docker tests are skipped (with a message) when Docker is not available.
test:
	HAPROXY_IMAGE=$(IMAGE) python3 -m unittest discover -s tests -v

# No Docker needed: the peak_users.py tests only.
unit:
	python3 -m unittest tests.test_peak_users -v

# Fail instead of skipping when Docker is missing (what CI does).
check:
	REQUIRE_DOCKER=1 HAPROXY_IMAGE=$(IMAGE) python3 -m unittest discover -s tests -v

.PHONY: init sign verify
.build/catalog-tool: CatalogTool.swift
	mkdir -p .build
	xcrun swiftc -swift-version 6 -O CatalogTool.swift -o $@

init sign verify: .build/catalog-tool
	.build/catalog-tool $@

.PHONY: test
test: .build/catalog-tool
	bash test.sh

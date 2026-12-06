import { describe, expect, it } from "vitest";
import { buildExportFileName, sanitizeFileName } from "./exporters";

describe("sanitizeFileName & buildExportFileName", () => {
  it("sanitizes slashes, spaces, and special characters", () => {
    expect(sanitizeFileName("octocat/hello world!")).toBe(
      "octocat-hello-world",
    );
    expect(sanitizeFileName("..//bad:name?")).toBe("bad-name");
    expect(sanitizeFileName("valid_repo-123")).toBe("valid_repo-123");
    expect(sanitizeFileName("///")).toBe("diagram");
  });

  it("builds <repo>-<mode>.<ext> filenames safely", () => {
    expect(
      buildExportFileName("testdrivenio/fastapi-crud-async", "architecture", "png"),
    ).toBe("testdrivenio-fastapi-crud-async-architecture.png");
    expect(
      buildExportFileName("spring-guides/gs-rest-service", "sequence", "svg"),
    ).toBe("spring-guides-gs-rest-service-sequence.svg");
    expect(
      buildExportFileName("pallets/itsdangerous", "er", "excalidraw"),
    ).toBe("pallets-itsdangerous-er.excalidraw");
  });
});

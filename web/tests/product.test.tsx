// @vitest-environment jsdom
import React from "react";
import { afterEach, describe, expect, it } from "vitest";
import { cleanup, render, screen } from "@testing-library/react";
import ProductPage from "../pages/product";

afterEach(() => cleanup());

describe("public product page", () => {
  it("explains the product and the current release status", () => {
    render(<ProductPage />);
    const heroHeading = screen.getByText((_content, element) =>
      element?.tagName === "H1" && Boolean(element.textContent?.includes("Understand every")),
    );
    expect(heroHeading.textContent).toContain("agent run.");
    expect(screen.getByText(/Local MVP · hosted service in preparation/i)).toBeTruthy();
    expect(screen.getByText(/public signup and paid plans are not available yet/i)).toBeTruthy();
  });

  it("describes the core workflow and links to the source repository", () => {
    render(<ProductPage />);
    expect(screen.getByRole("heading", { name: /Debug the execution/i })).toBeTruthy();
    expect(screen.getByRole("heading", { name: /From Python code to useful insight/i })).toBeTruthy();
    const sourceLinks = screen.getAllByRole("link", { name: /AgentTrace|Explore the project|View source on GitHub/i });
    expect(sourceLinks.some((link) => link.getAttribute("href") === "https://github.com/marcellabongiolo/AgentTrace")).toBe(true);
    expect(screen.getByRole("link", { name: /Run the local demo/i }).getAttribute("href")).toBe(
      "https://github.com/marcellabongiolo/AgentTrace/blob/main/docs/portfolio-demo-guide.md",
    );
  });
});

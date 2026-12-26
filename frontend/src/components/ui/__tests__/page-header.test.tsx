/**
 * @jest-environment node
 */
import { renderToStaticMarkup } from "react-dom/server";
import { Search } from "lucide-react";

import { PageHeader } from "../page-header";

describe("PageHeader (Batch 8)", () => {
  it("renders title, subtitle and icon", () => {
    const html = renderToStaticMarkup(
      <PageHeader icon={Search} title="العنوان" subtitle="وصف قصير" />,
    );
    expect(html).toContain("العنوان");
    expect(html).toContain("وصف قصير");
    expect(html).toContain("<h1");
    expect(html).toContain("<svg");
  });

  it("renders actions when provided", () => {
    const html = renderToStaticMarkup(
      <PageHeader title="T" actions={<button type="button">Go</button>} />,
    );
    expect(html).toContain("Go");
  });

  it("applies destructive tone classes", () => {
    const html = renderToStaticMarkup(
      <PageHeader title="Breaking" tone="destructive" />,
    );
    expect(html).toContain("text-destructive");
  });
});

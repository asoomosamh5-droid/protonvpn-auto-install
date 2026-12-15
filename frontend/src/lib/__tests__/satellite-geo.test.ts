import { bbToCenter, bbToPolygon, acqColor } from "../satellite-geo";

describe("bbToCenter", () => {
  it("converts object bbox to center", () => {
    const result = bbToCenter({ west: -180, south: -90, east: 180, north: 90 });
    expect(result).toEqual({ lat: 0, lng: 0 });
  });

  it("converts array bbox to center", () => {
    const result = bbToCenter([-180, -90, 180, 90]);
    expect(result).toEqual({ lat: 0, lng: 0 });
  });

  it("returns null for invalid bbox object missing fields", () => {
    const result = bbToCenter({ west: -180, south: -90 });
    expect(result).toBeNull();
  });

  it("returns null for non-bbox input", () => {
    const result = bbToCenter(null);
    expect(result).toBeNull();
    const result2 = bbToCenter("invalid");
    expect(result2).toBeNull();
  });
});

describe("bbToPolygon", () => {
  it("creates valid polygon from object bbox within ranges", () => {
    const result = bbToPolygon({ west: -10, south: 20, east: 30, north: 50 });
    expect(result).toEqual([
      [-10, 20], [30, 20], [30, 50], [-10, 50], [-10, 20],
    ]);
  });

  it("creates valid polygon from array bbox", () => {
    const result = bbToPolygon([-10, 20, 30, 50]);
    expect(result).toEqual([
      [-10, 20], [30, 20], [30, 50], [-10, 50], [-10, 20],
    ]);
  });

  it("returns null for bbox with west >= east", () => {
    const result = bbToPolygon({ west: 30, south: 20, east: 30, north: 50 });
    expect(result).toBeNull();
  });

  it("returns null for bbox with south >= north", () => {
    const result = bbToPolygon({ west: -10, south: 50, east: 30, north: 50 });
    expect(result).toBeNull();
  });

  it("returns null for longitude out of range (west < -180)", () => {
    const result = bbToPolygon({ west: -200, south: 20, east: 30, north: 50 });
    expect(result).toBeNull();
  });

  it("returns null for longitude out of range (east > 180)", () => {
    const result = bbToPolygon({ west: -10, south: 20, east: 200, north: 50 });
    expect(result).toBeNull();
  });

  it("returns null for latitude out of range (south < -90)", () => {
    const result = bbToPolygon({ west: -10, south: -100, east: 30, north: 50 });
    expect(result).toBeNull();
  });

  it("returns null for latitude out of range (north > 90)", () => {
    const result = bbToPolygon({ west: -10, south: 20, east: 30, north: 100 });
    expect(result).toBeNull();
  });

  it("handles metadata_only acquisition type color", () => {
    expect(acqColor("metadata_only")).toBe("#94a3b8");
  });

  it("handles live acquisition type color", () => {
    expect(acqColor("live")).toBe("#ef4444");
  });

  it("handles near_real_time acquisition type color", () => {
    expect(acqColor("near_real_time")).toBe("#38bdf8");
  });

  it("handles recent acquisition type color", () => {
    expect(acqColor("recent")).toBe("#22c55e");
  });

  it("handles archive acquisition type color", () => {
    expect(acqColor("archive")).toBe("#64748b");
  });

  it("returns default color for unknown type", () => {
    expect(acqColor(null)).toBe("#64748b");
    expect(acqColor("unknown")).toBe("#64748b");
    expect(acqColor("")).toBe("#64748b");
  });
});

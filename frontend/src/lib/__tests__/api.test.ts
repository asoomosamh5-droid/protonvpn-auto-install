import { api } from "../api";

describe("api.searchSatellites - bbox serialization", () => {
  const originalFetch = global.fetch;

  beforeEach(() => {
    global.fetch = jest.fn().mockResolvedValue({
      ok: true,
      json: () => Promise.resolve({ items: [], total: 0, page: 1, page_size: 200, has_next: false, filters_applied: {} }),
    });
  });

  afterEach(() => {
    global.fetch = originalFetch;
  });

  it("serializes bbox as bbox_west, bbox_south, bbox_east, bbox_north", async () => {
    await api.searchSatellites({ bbox: { west: -10, south: 20, east: 30, north: 50 } });
    const url = (global.fetch as jest.Mock).mock.calls[0][0];
    expect(url).toContain("bbox_west=-10");
    expect(url).toContain("bbox_south=20");
    expect(url).toContain("bbox_east=30");
    expect(url).toContain("bbox_north=50");
  });

  it("does not include bbox params when bbox is undefined", async () => {
    await api.searchSatellites({});
    const url = (global.fetch as jest.Mock).mock.calls[0][0];
    expect(url).not.toContain("bbox_west");
    expect(url).not.toContain("bbox_south");
    expect(url).not.toContain("bbox_east");
    expect(url).not.toContain("bbox_north");
  });

  it("includes temporal params when provided", async () => {
    await api.searchSatellites({
      datetime_from: "2024-01-01T00:00:00Z",
      datetime_to: "2024-12-31T23:59:59Z",
    });
    const url = (global.fetch as jest.Mock).mock.calls[0][0];
    expect(url).toContain("datetime_from=2024-01-01T00%3A00%3A00Z");
    expect(url).toContain("datetime_to=2024-12-31T23%3A59%3A59Z");
  });

  it("includes provider_id when provided", async () => {
    await api.searchSatellites({ provider_id: "sentinel-hub" });
    const url = (global.fetch as jest.Mock).mock.calls[0][0];
    expect(url).toContain("provider_id=sentinel-hub");
  });

  it("includes satellite name when provided", async () => {
    await api.searchSatellites({ satellite: "Sentinel-2A" });
    const url = (global.fetch as jest.Mock).mock.calls[0][0];
    expect(url).toContain("satellite=Sentinel-2A");
  });

  it("includes sensor when provided", async () => {
    await api.searchSatellites({ sensor: "MSI" });
    const url = (global.fetch as jest.Mock).mock.calls[0][0];
    expect(url).toContain("sensor=MSI");
  });

  it("includes collection when provided", async () => {
    await api.searchSatellites({ collection: "S2MSI1C" });
    const url = (global.fetch as jest.Mock).mock.calls[0][0];
    expect(url).toContain("collection=S2MSI1C");
  });

  it("includes max_cloud_cover when provided", async () => {
    await api.searchSatellites({ max_cloud_cover: 30 });
    const url = (global.fetch as jest.Mock).mock.calls[0][0];
    expect(url).toContain("max_cloud_cover=30");
  });

  it("includes min_spatial_resolution when provided", async () => {
    await api.searchSatellites({ min_spatial_resolution: 10 });
    const url = (global.fetch as jest.Mock).mock.calls[0][0];
    expect(url).toContain("min_spatial_resolution=10");
  });

  it("includes max_spatial_resolution when provided", async () => {
    await api.searchSatellites({ max_spatial_resolution: 60 });
    const url = (global.fetch as jest.Mock).mock.calls[0][0];
    expect(url).toContain("max_spatial_resolution=60");
  });

  it("sends acquisition_type as provided (component filters 'all' before calling)", async () => {
    await api.searchSatellites({ acquisition_type: "live" });
    const url = (global.fetch as jest.Mock).mock.calls[0][0];
    expect(url).toContain("acquisition_type=live");
  });

  it("includes availability_status when provided and not 'all'", async () => {
    await api.searchSatellites({ availability_status: "available" });
    const url = (global.fetch as jest.Mock).mock.calls[0][0];
    expect(url).toContain("availability_status=available");
  });

  it("includes verification_status when provided and not 'all'", async () => {
    await api.searchSatellites({ verification_status: "verified" });
    const url = (global.fetch as jest.Mock).mock.calls[0][0];
    expect(url).toContain("verification_status=verified");
  });

  it("includes page and size params when provided", async () => {
    await api.searchSatellites({ page: 2, size: 50 });
    const url = (global.fetch as jest.Mock).mock.calls[0][0];
    expect(url).toContain("page=2");
    expect(url).toContain("size=50");
  });

  it("only sends size when page not provided", async () => {
    await api.searchSatellites({ size: 200 });
    const url = (global.fetch as jest.Mock).mock.calls[0][0];
    expect(url).toContain("size=200");
    expect(url).not.toContain("page=");
  });

  it("skips empty string values", async () => {
    await api.searchSatellites({ provider_id: "" });
    const url = (global.fetch as jest.Mock).mock.calls[0][0];
    expect(url).not.toContain("provider_id");
  });
});

describe("api.getSatelliteProviders", () => {
  const originalFetch = global.fetch;

  beforeEach(() => {
    global.fetch = jest.fn().mockResolvedValue({
      ok: true,
      json: () => Promise.resolve([{ name: "sentinel-hub", configured: true }, { name: "copernicus", configured: false }]),
    });
  });

  afterEach(() => {
    global.fetch = originalFetch;
  });

  it("calls /satellites/providers endpoint", async () => {
    await api.getSatelliteProviders();
    const url = (global.fetch as jest.Mock).mock.calls[0][0];
    expect(url).toContain("/satellites/providers");
  });

  it("returns array of providers with name and configured", async () => {
    const result = await api.getSatelliteProviders();
    expect(result).toEqual([{ name: "sentinel-hub", configured: true }, { name: "copernicus", configured: false }]);
  });
});

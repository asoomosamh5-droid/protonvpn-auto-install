/**
 * @jest-environment node
 */
import { renderToStaticMarkup } from "react-dom/server";

import { LIVE_CHANNELS, LiveTv } from "../live-tv";

describe("LiveTv (Batch 9)", () => {
  it("embeds the official YouTube live player for every channel", () => {
    const html = renderToStaticMarkup(<LiveTv />);
    for (const ch of LIVE_CHANNELS) {
      expect(html).toContain(`channel_id=${ch.channelId}`);
    }
    expect(html).toContain("youtube-nocookie.com/embed/live_stream");
    expect(html).toContain("<iframe");
  });

  it("carries at least five distinct verified channel ids", () => {
    const ids = LIVE_CHANNELS.map((c) => c.channelId);
    expect(new Set(ids).size).toBe(ids.length);
    expect(ids.length).toBeGreaterThanOrEqual(5);
    for (const id of ids) expect(id).toMatch(/^UC[\w-]{22}$/);
  });
});

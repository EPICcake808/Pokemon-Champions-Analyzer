import { NextResponse } from "next/server";

import bundledFeed from "../../../../public/meta-snapshots.json";
import { isDatabaseConfigured } from "@/db";
import { getPublishedMetaSnapshot, publishedMetaSnapshotDocumentSchema, type PublishedMetaSnapshotDocument } from "@/lib/meta-snapshots";
import catalog from "@/lib/fallback-regulation-catalog.json";

export const runtime = "nodejs";

function publishedIsCurrent(published: PublishedMetaSnapshotDocument, bundled: PublishedMetaSnapshotDocument) {
  const remoteDate = published.provenance?.latestTournamentDate;
  const bundledDate = bundled.provenance?.latestTournamentDate;
  if (remoteDate && bundledDate && remoteDate !== bundledDate) return remoteDate > bundledDate;
  return !bundled.updatedAt || Boolean(published.updatedAt && Date.parse(published.updatedAt) >= Date.parse(bundled.updatedAt));
}

export async function GET(request: Request) {
  const regulationId = new URL(request.url).searchParams.get("regulationId")?.trim() || catalog.default_regulation_id;
  const headers = { "Cache-Control": "public, s-maxage=300, stale-while-revalidate=600" };
  const match = bundledFeed.regulations.find((document) => document.regulationId === regulationId);
  const bundled = match && publishedMetaSnapshotDocumentSchema.parse(match);
  let storageUnavailable = false;
  if (isDatabaseConfigured()) {
    try {
      const snapshot = await getPublishedMetaSnapshot(regulationId);
      if (snapshot && (!bundled || publishedIsCurrent(snapshot, bundled))) {
        return NextResponse.json(snapshot, { headers });
      }
    } catch {
      storageUnavailable = true;
    }
  }

  if (bundled) {
    return NextResponse.json({
      ...bundled,
      refreshedAt: bundled.updatedAt ?? bundledFeed.generatedAt,
      sourceUrl: "/meta-snapshots.json",
    }, { headers });
  }

  return NextResponse.json(
    { message: storageUnavailable ? "Meta snapshot storage is temporarily unavailable." : `No published meta snapshot exists for ${regulationId}.` },
    { status: storageUnavailable ? 503 : 404 },
  );
}

import { auth } from "@/auth";
import { AnalyzerWorkspace } from "@/components/analyzer-workspace";
import fallbackSampleAnalysis from "@/lib/fallback-sample-analysis.json";
import fallbackRegulationCatalog from "@/lib/fallback-regulation-catalog.json";
import { isAuthConfigured, isGoogleAuthConfigured } from "@/lib/auth/runtime";
import { getFeaturedExampleTeams } from "@/lib/example-teams";
import { getHostedChangelog, getRegulationCatalog, runPokemonAnalyzer } from "@/lib/python-analyzer";
import { listSavedTeamsForUser } from "@/lib/saved-teams";
import { GENERATED_CHANGELOG_CONTENT } from "@/lib/generated-changelog";
import { PLAY_GUIDE_CONTENT } from "@/lib/site-documents";
import type {
  AuthCapabilitySummary,
  AuthSessionUser,
  PokemonTeamAnalysis,
  RegulationCatalogPayload,
  SavedTeamRecord,
} from "@/lib/types";

export const dynamic = "force-dynamic";

const USE_BUNDLED_DEV_SNAPSHOT = process.env.POKEMON_ANALYZER_USE_BUNDLED_DEV_SNAPSHOT?.trim() === "1";

async function loadChangelogContent() {
  const hostedChangelog = await getHostedChangelog();
  if (hostedChangelog) {
    return hostedChangelog;
  }

  return GENERATED_CHANGELOG_CONTENT;
}

export default async function Home() {
  let regulationCatalog = fallbackRegulationCatalog as unknown as RegulationCatalogPayload;
  const initialLoadIssues: string[] = [];
  const changelogContent = await loadChangelogContent();

  if (USE_BUNDLED_DEV_SNAPSHOT) {
    initialLoadIssues.push(
      "Showing the bundled analysis snapshot for the initial load. Refresh analysis to fetch live results.",
    );
  } else {
    try {
      regulationCatalog = await getRegulationCatalog();
    } catch {
      initialLoadIssues.push(
        "Showing the bundled regulation catalog while the live catalog is unavailable.",
      );
    }
  }

  const exampleTeams = await getFeaturedExampleTeams();
  const initialRegulationId = regulationCatalog.default_regulation_id;
  const initialExample =
    exampleTeams.find((example) => example.regulationId === initialRegulationId) ?? exampleTeams[0];

  let initialAnalysis = fallbackSampleAnalysis as unknown as PokemonTeamAnalysis;
  if (!USE_BUNDLED_DEV_SNAPSHOT) {
    const initialResult = await runPokemonAnalyzer(initialExample.teamText, initialRegulationId);
    if (initialResult.ok) {
      initialAnalysis = initialResult.analysis;
    } else {
      initialLoadIssues.push(initialResult.message);
      if (initialAnalysis.regulation_id === initialRegulationId) {
        initialLoadIssues.push("Showing the bundled sample analysis.");
      }
    }
  }

  const initialAnalysisError = initialLoadIssues.length ? initialLoadIssues.join(" ") : null;

  const authCapabilities: AuthCapabilitySummary = {
    nativeAuthEnabled: isAuthConfigured(),
    googleAuthEnabled: isGoogleAuthConfigured(),
  };
  let initialSessionUser: AuthSessionUser | null = null;
  let initialSavedTeams: SavedTeamRecord[] = [];

  if (authCapabilities.nativeAuthEnabled) {
    const session = await auth();
    if (session?.user?.id) {
      initialSessionUser = {
        id: session.user.id,
        username: session.user.username ?? null,
        name: session.user.name ?? null,
        email: session.user.email ?? null,
        image: session.user.image ?? null,
      };
      initialSavedTeams = await listSavedTeamsForUser(session.user.id);
    }
  }

  return (
    <AnalyzerWorkspace
      initialAnalysis={initialAnalysis}
      initialAnalysisError={initialAnalysisError}
      initialTeamText={initialExample.teamText}
      initialRegulationId={initialRegulationId}
      exampleTeams={exampleTeams}
      initialSessionUser={initialSessionUser}
      initialSavedTeams={initialSavedTeams}
      regulationOptions={regulationCatalog.regulations}
      authCapabilities={authCapabilities}
      changelogContent={changelogContent}
      playGuideContent={PLAY_GUIDE_CONTENT}
    />
  );
}

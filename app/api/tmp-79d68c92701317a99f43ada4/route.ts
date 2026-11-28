// TEMPORARY (removed right after use): Buckley#NA0's own older ranked games for a then-vs-now comparison.
import { NextResponse } from "next/server";

export const dynamic = "force-dynamic";
export const maxDuration = 30;
const A = "https://americas.api.riotgames.com";
const H = () => ({ "X-Riot-Token": process.env.RIOT_API_KEY ?? "", "User-Agent": "custy.gg" });
class RiotErr extends Error { constructor(public status: number, public retry: string | null) { super(`Riot ${status}`); } }
const get = async (u: string) => {
  const r = await fetch(u, { headers: H(), cache: "no-store" });
  if (!r.ok) throw new RiotErr(r.status, r.headers.get("retry-after"));
  return r.json();
};

export async function GET(req: Request) {
  const q = new URL(req.url).searchParams;
  try {
    const acct = await get(`${A}/riot/account/v1/accounts/by-riot-id/Buckley/NA0`);
    const match = q.get("match");
    if (!match) {
      const start = Number(q.get("startTime")), end = Number(q.get("endTime")), idx = Number(q.get("start") ?? 0);
      if (!start || !end) return NextResponse.json({ error: "startTime/endTime" }, { status: 400 });
      const ids = await get(`${A}/lol/match/v5/matches/by-puuid/${acct.puuid}/ids?queue=420&startTime=${start}&endTime=${end}&start=${idx}&count=100`);
      return NextResponse.json({ ids });
    }
    if (!/^NA1_\d+$/.test(match)) return NextResponse.json({ error: "match" }, { status: 400 });
    const m = await get(`${A}/lol/match/v5/matches/${match}`);
    if (!m.info.participants.some((p: { puuid: string }) => p.puuid === acct.puuid)) return NextResponse.json({ error: "not Buckley's game" }, { status: 400 });
    const tl = await get(`${A}/lol/match/v5/matches/${match}/timeline`);
    return NextResponse.json({ me: acct.puuid, match: m, timeline: tl });
  } catch (e) {
    if (e instanceof RiotErr) return NextResponse.json({ error: e.message, retry: e.retry }, { status: e.status === 429 ? 429 : 502 });
    return NextResponse.json({ error: (e as Error).message }, { status: 502 });
  }
}

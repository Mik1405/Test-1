import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { createFileRoute } from "@tanstack/react-router";
import { useState } from "react";

import { bestellungenAuswertung, bestellungenImport, bestellungenWarengruppen } from "@/api/generated/sdk.gen";
import type { AuswertungResponse, ImportResult } from "@/api/generated/types.gen";
import { useAppName } from "@/app-name";

export const Route = createFileRoute("/")({
  component: Home,
});

const eur = new Intl.NumberFormat("de-DE", { style: "currency", currency: "EUR" });
const num = new Intl.NumberFormat("de-DE");

function Home() {
  const appName = useAppName();
  const queryClient = useQueryClient();

  const [von, setVon] = useState("");
  const [bis, setBis] = useState("");
  const [gewaehlt, setGewaehlt] = useState<Set<string>>(new Set());
  const [datei, setDatei] = useState<File | null>(null);
  const [importMeldung, setImportMeldung] = useState<string | null>(null);
  const [importFehler, setImportFehler] = useState<string | null>(null);

  const warengruppenQuery = useQuery({
    queryKey: ["warengruppen"],
    queryFn: async () => {
      const { data } = await bestellungenWarengruppen();
      return data ?? [];
    },
  });

  const auswertungQuery = useQuery({
    queryKey: ["auswertung", von, bis, [...gewaehlt].sort()],
    queryFn: async () => {
      const { data, error } = await bestellungenAuswertung({
        query: {
          von: von || undefined,
          bis: bis || undefined,
          warengruppe: gewaehlt.size > 0 ? [...gewaehlt] : undefined,
        },
      });
      if (error) throw new Error(JSON.stringify(error));
      return data as AuswertungResponse;
    },
  });

  const importMutation = useMutation({
    mutationFn: async (file: File) => {
      const { data, error } = await bestellungenImport({ body: { datei: file } });
      if (error) throw new Error(typeof error === "object" && error && "detail" in error ? String(error.detail) : "Import fehlgeschlagen");
      return data as ImportResult;
    },
    onSuccess: (result) => {
      setImportMeldung(`${result.inserted} neu angelegt, ${result.updated} aktualisiert.`);
      setImportFehler(null);
      setDatei(null);
      queryClient.invalidateQueries({ queryKey: ["warengruppen"] });
      queryClient.invalidateQueries({ queryKey: ["auswertung"] });
    },
    onError: (error) => {
      setImportFehler(error instanceof Error ? error.message : "Import fehlgeschlagen");
      setImportMeldung(null);
    },
  });

  const toggleGruppe = (g: string) => {
    setGewaehlt((prev) => {
      const next = new Set(prev);
      if (next.has(g)) next.delete(g);
      else next.add(g);
      return next;
    });
  };

  const auswertung = auswertungQuery.data;
  const maxWert = auswertung?.eintraege.reduce((m, e) => Math.max(m, Number(e.gesamtwert)), 0) ?? 0;

  return (
    <main className="mx-auto flex min-h-full max-w-5xl flex-col gap-6 p-8">
      <header>
        <p className="text-sm text-neutral-500">Einkauf · Bestelldaten</p>
        <h1 className="text-3xl font-semibold">{appName}</h1>
      </header>

      <section className="rounded-lg border border-neutral-200 p-4">
        <h2 className="mb-2 text-lg font-medium">Excel importieren</h2>
        <p className="mb-3 text-sm text-neutral-500">
          Spalten: Bestellnummer, Bestelldatum, Warengruppe, Bestellwert (optional: Menge, Lieferant).
          Beim Re-Import werden bekannte Bestellnummern aktualisiert.
        </p>
        <div className="flex flex-wrap items-center gap-3">
          <input
            type="file"
            accept=".xlsx"
            onChange={(e) => setDatei(e.target.files?.[0] ?? null)}
            className="text-sm"
          />
          <button
            type="button"
            disabled={!datei || importMutation.isPending}
            onClick={() => datei && importMutation.mutate(datei)}
            className="rounded bg-neutral-900 px-4 py-2 text-sm text-white disabled:opacity-40"
          >
            {importMutation.isPending ? "Importiere …" : "Importieren"}
          </button>
        </div>
        {importMeldung && <p className="mt-2 text-sm text-green-700">{importMeldung}</p>}
        {importFehler && <p className="mt-2 text-sm text-red-700">{importFehler}</p>}
      </section>

      <section className="rounded-lg border border-neutral-200 p-4">
        <h2 className="mb-2 text-lg font-medium">Filter</h2>
        <div className="flex flex-wrap gap-4">
          <label className="flex flex-col gap-1 text-sm">
            Von
            <input type="date" value={von} onChange={(e) => setVon(e.target.value)} className="rounded border border-neutral-300 px-2 py-1" />
          </label>
          <label className="flex flex-col gap-1 text-sm">
            Bis
            <input type="date" value={bis} onChange={(e) => setBis(e.target.value)} className="rounded border border-neutral-300 px-2 py-1" />
          </label>
        </div>
        {warengruppenQuery.data && warengruppenQuery.data.length > 0 && (
          <div className="mt-3">
            <p className="mb-1 text-sm text-neutral-500">Warengruppen (keine Auswahl = alle)</p>
            <div className="flex flex-wrap gap-2">
              {warengruppenQuery.data.map((g) => (
                <label key={g} className="flex items-center gap-1 rounded border border-neutral-200 px-2 py-1 text-sm">
                  <input type="checkbox" checked={gewaehlt.has(g)} onChange={() => toggleGruppe(g)} />
                  {g}
                </label>
              ))}
            </div>
          </div>
        )}
      </section>

      <section className="rounded-lg border border-neutral-200 p-4">
        <h2 className="mb-2 text-lg font-medium">Auswertung nach Warengruppe</h2>
        {auswertungQuery.isLoading && <p className="text-sm text-neutral-500">Lade …</p>}
        {auswertungQuery.isError && <p className="text-sm text-red-700">Auswertung fehlgeschlagen.</p>}
        {auswertung && (
          <>
            <div className="mb-4 flex gap-6">
              <div>
                <p className="text-sm text-neutral-500">Bestellungen</p>
                <p className="text-2xl font-semibold">{num.format(auswertung.summe_anzahl)}</p>
              </div>
              <div>
                <p className="text-sm text-neutral-500">Gesamtwert</p>
                <p className="text-2xl font-semibold">{eur.format(Number(auswertung.summe_gesamtwert))}</p>
              </div>
            </div>
            {auswertung.eintraege.length === 0 ? (
              <p className="text-sm text-neutral-500">Keine Bestellungen im gewählten Zeitraum.</p>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-sm">
                  <thead>
                    <tr className="border-b border-neutral-200 text-left text-neutral-500">
                      <th className="py-2 pr-4 font-medium">Warengruppe</th>
                      <th className="py-2 pr-4 font-medium">Anzahl</th>
                      <th className="py-2 pr-4 font-medium">Gesamtwert</th>
                      <th className="py-2 font-medium">Anteil</th>
                    </tr>
                  </thead>
                  <tbody>
                    {auswertung.eintraege.map((e) => {
                      const wert = Number(e.gesamtwert);
                      const anteil = maxWert > 0 ? (wert / maxWert) * 100 : 0;
                      return (
                        <tr key={e.warengruppe} className="border-b border-neutral-100">
                          <td className="py-2 pr-4">{e.warengruppe}</td>
                          <td className="py-2 pr-4">{num.format(e.anzahl)}</td>
                          <td className="py-2 pr-4">{eur.format(wert)}</td>
                          <td className="py-2">
                            <div className="h-2 w-40 rounded bg-neutral-100">
                              <div className="h-2 rounded bg-neutral-800" style={{ width: `${anteil}%` }} />
                            </div>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </>
        )}
      </section>
    </main>
  );
}

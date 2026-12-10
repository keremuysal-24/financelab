// Values arrive as strings from the API so they are never turned into floats.
type Shown = { value: string; display: string };
export type KeyRate = { maturity: number; key_rate_duration: Shown; share: Shown };
export type CurveRisk = { key_rates: KeyRate[]; total_duration: Shown };

const NUM = { whiteSpace: "nowrap", paddingLeft: 16 } as const;

// Where on the curve the exposure sits: one column per key rate, adding up to the total duration.
export default function KeyRates({ risk, label }: { risk: CurveRisk; label: string }) {
  return (
    <table className="ledger">
      <thead>
        <tr>
          <th scope="col">{label}</th>
          {risk.key_rates.map((k) => <td style={NUM} key={k.maturity}><b>{k.maturity}y</b></td>)}
          <td style={NUM}><b>Total</b></td>
        </tr>
      </thead>
      <tbody>
        <tr>
          <th scope="row">Key-rate duration</th>
          {risk.key_rates.map((k) => <td style={NUM} key={k.maturity}>{k.key_rate_duration.display.replace(" years", "")}</td>)}
          <td style={NUM}><b>{risk.total_duration.display}</b></td>
        </tr>
        <tr>
          <th scope="row">Share of the total</th>
          {risk.key_rates.map((k) => <td style={NUM} key={k.maturity}>{k.share.display}</td>)}
          <td style={NUM}>100%</td>
        </tr>
      </tbody>
    </table>
  );
}

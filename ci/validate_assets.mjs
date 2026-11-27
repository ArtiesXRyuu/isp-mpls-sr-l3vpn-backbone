import { readdirSync, readFileSync } from "node:fs";
import Ajv from "ajv";
import addFormats from "ajv-formats";
import { JSDOM } from "jsdom";

if (process.argv[2] === "diagrams") {
  const { window } = new JSDOM("");
  globalThis.window = window;
  globalThis.document = window.document;
  const { default: mermaid } = await import("mermaid");
  mermaid.initialize({ startOnLoad: false, securityLevel: "strict" });
  const files = readdirSync("diagrams").filter((file) => file.endsWith(".mmd")).sort();
  if (!files.length) throw new Error("No Mermaid diagrams found");
  for (const file of files) {
    const { diagramType } = await mermaid.parse(readFileSync(`diagrams/${file}`, "utf8"));
    console.log(`PASS Mermaid ${file} (${diagramType})`);
  }
} else if (process.argv[2] === "topology") {
  const [schemaFile, topologyFile] = process.argv.slice(3);
  const decode = (name) => JSON.parse(readFileSync(name, "utf8"));
  const schema = decode(schemaFile);
  const topology = decode(topologyFile);
  const validate = addFormats(new Ajv({ strict: false, allErrors: true })).compile(schema);
  const deployment = structuredClone(topology);
  deployment.mgmt["ipv4-subnet"] = "10.254.250.0/27";
  deployment.topology.defaults.labels = { "org.isp-mpls-sr-l3vpn.deployment": "schema-check" };
  for (const candidate of [topology, deployment]) {
    if (!validate(candidate)) throw new Error(JSON.stringify(validate.errors));
  }
} else {
  throw new Error("Expected diagrams or topology validation");
}

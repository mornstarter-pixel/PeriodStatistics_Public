import { defineConfig, loadEnv } from "vite";
import react from "@vitejs/plugin-react";
import { fileURLToPath, URL } from "node:url";
export default defineConfig(function (_a) {
    var _b;
    var mode = _a.mode;
    var env = loadEnv(mode, process.cwd(), "");
    var rawBase = ((_b = env.VITE_APP_BASE_PATH) !== null && _b !== void 0 ? _b : "").trim() || "/period-management";
    var normalizedBase = !rawBase || rawBase === "/" ? "/" : "/".concat(rawBase.replace(/^\/+|\/+$/g, ""), "/");
    return {
        base: normalizedBase,
        plugins: [react()],
        resolve: {
            alias: {
                "@": fileURLToPath(new URL("./src", import.meta.url)),
            },
        },
        server: {
            host: "0.0.0.0",
            port: 5173,
        },
    };
});

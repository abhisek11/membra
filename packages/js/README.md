# membra-guard (JavaScript)

A zero-dependency client for the [Membra](https://github.com/abhisek11/membra) gateway.
Detection runs in the gateway, so JavaScript gets the same rules and policy as Python.

Not yet published to npm. Run the gateway (`membra gateway`), then:

```js
import { Membra } from "membra-guard";

const membra = new Membra({ url: "http://127.0.0.1:8100" });
const shell = membra.guardTool("shell", async ({ command }) => run(command));
```

To guard model traffic instead, point your SDK's `baseURL` at the gateway.

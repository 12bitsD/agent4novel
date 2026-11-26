import type { AppType } from '../src/api.js'
import { productionApiRouteInventory } from './production-api-route-inventory.js'

type Assert<T extends true> = T
type _AppTypeIsNotEmpty = Assert<keyof AppType extends never ? false : true>
type _AppTypeIsNotAny = Assert<0 extends (1 & AppType) ? false : true>

// Keep this file as a type-only gate. It is included by server tsconfig and
// deliberately has no runtime assertions or casts.
void productionApiRouteInventory

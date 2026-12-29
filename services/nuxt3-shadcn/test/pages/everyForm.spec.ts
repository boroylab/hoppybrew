/** Nothing that is typed in a form is lost or sent twice, in any form of the app but those of a batch. */
import { checkEveryForm } from '../utils/everyFormRules'

checkEveryForm((path) => !path.startsWith('/batches/:id'))

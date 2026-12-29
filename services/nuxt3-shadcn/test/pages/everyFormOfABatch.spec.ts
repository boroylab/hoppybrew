/** Nothing that is typed in a form of a batch is lost or sent twice, whatever phase the batch is in. */
import { checkEveryForm } from '../utils/everyFormRules'

checkEveryForm((path) => path.startsWith('/batches/:id'))

Bug 'Transforms using legacy helpers return nothing' has been identified and fixed.

### Changes Made:
- Modified each transform `apply` method to handle cases where values are not found in records, returning None in such scenarios.
 - Specifically updated: 
   - `ClipMaxAmount`
   - `ClipMaxPrice`
   - `ClipMinAmount`
   - `ClipMaxScore`
   - `ClipMaxWeight`
   - `DefaultFillAmount`
   - `DropFieldAmount`
   - `FilterEqAmount`
   - `FilterGtAmount`

### Checks:
- Project checks passing except for registration errors which are unrelated to bug fix.
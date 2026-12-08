# SuavePlan Load Image picture box: design

Approved in conversation on 2026-12-05.

## What it does

- Upload button, drag-and-drop and paste, as on ComfyUI's Load Image. Files are copied to the input folder unchanged.
- The list shows the pictures in the input folder and every encrypted file there.
- An ordinary picture is loaded by ComfyUI's own Load Image code. The lock does not matter.
- An encrypted picture needs the key unlocked to run. The box shows it decrypted while unlocked and as noise while locked, including after a lock by timer.
- Dropping an encrypted picture on empty canvas still restores its workflow.

## Where the decrypted picture goes

- The page asks `POST /suaveplan/picture` and lays the answer over the box as ComfyUI's live preview. It lives in the page's memory; the response is `no-store`.
- Nodes 2.0 draws a live preview in a panel of its own, under the node's picture, which showed it twice. A loader that has held an encrypted picture has its own picture turned off, and with it that panel's hover buttons; the right-click menu stays.
- A run sends it again from the node, because ComfyUI drops a node's preview when the node starts. Where nothing sends it back (an ordinary picture on a loader that has held an encrypted one, or a failed run), the page lays it again within half a second.
- The page follows the lock every 5 seconds. A browser slows a background tab, so it also looks again as soon as it is shown.
- A file that is gone or is not a picture empties a box that held an encrypted one (a one pixel picture, since one that fails to load leaves the last one drawn).
- Crop Image, Painter, Compare Images, Create Bounding Boxes, the 3D camera view and the layer editor show it while unlocked. Tried on 2026-12-05: none uploaded it (Painter uploads its strokes only).
- Running the workflow can write unencrypted copies to ComfyUI's temp folder, wherever a connected node previews what it is given.
- While unlocked, anyone with the page open can see it, and the browser's Save or Copy Image make an unencrypted copy.
- A noise picture copied as an image, not as a file, loses its marker and is known by its pixels instead. Tried on 2026-12-06 with real pastes of a Windows program's copy and of ComfyUI's Copy Image.

## Not included

Mask painting on encrypted pictures: the mask editor opens the file on disk (the noise), and painting the real picture would write unencrypted copies. Saving there writes noise only and leaves the loader on a `clipspace-` copy that is not recognised; pick the original again.

## Approaches

- ComfyUI's own picture box (chosen): looks and behaves like Load Image, and nodes that read the loader's picture on screen see it. Laying the preview over it uses an event inside ComfyUI's page, which an update could change; the box would then show only the noise.
- An own picture box: less dependent on ComfyUI, but more code, a different look, and unseen by other nodes' on-screen tools.

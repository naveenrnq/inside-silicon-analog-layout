
gds read /home/user/nv_alay/alayout/flows/out/04_ota5t/OTA5T.gds
load OTA5T
select top cell
extract path /home/user/nv_alay/alayout/flows/out/05_pex_sim
extract all
ext2spice lvs
ext2spice cthresh 0
ext2spice -p /home/user/nv_alay/alayout/flows/out/05_pex_sim -o /home/user/nv_alay/alayout/flows/out/05_pex_sim/OTA5T_pex.spice

quit -noprompt

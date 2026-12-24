
gds read /home/user/nv_alay/alayout/flows/out/04_ota5t/OTA5T.gds
load OTA5T
select top cell
extract path /home/user/nv_alay/alayout/flows/out/04_ota5t
extract all
ext2spice lvs
ext2spice -p /home/user/nv_alay/alayout/flows/out/04_ota5t -o /home/user/nv_alay/alayout/flows/out/04_ota5t/OTA5T_lvs.spice

quit -noprompt

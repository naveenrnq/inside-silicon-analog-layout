
gds read /home/user/nv_alay/alayout/flows/out/04_ota5t/OTA5T.gds
load OTA5T
select top cell
drc style drc(full)
drc check
drc catchup
set n [drc list count total]
puts "NV_DRC_COUNT $n"
foreach {msg boxes} [drc listall why] {
    set b [lindex $boxes 0]
    puts "NV_DRC_ERR [llength $boxes] | $msg | $b"
}

quit -noprompt
